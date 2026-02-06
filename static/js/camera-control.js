let originalConfigs = {};
let isLiveViewActive = false;
let lastFrameTime = 0;
let lastAlertTime = 0;
const DSLR_STREAM_URL = "http://192.168.1.211:8080/stream.mjpg";
const WEBCAM_STREAM_URL = "http://192.168.1.211:8081/?action=stream";
let topLightId = null; // Store the ID of the top light (pin 24)

// --- Studio Toast System ---
function showAlert(message, type) {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `studio-toast studio-toast--${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.classList.add("removing");
    toast.addEventListener("animationend", () => toast.remove());
  }, 3000);
}

function getCSRFToken() {
  let csrftoken = null;
  document.cookie.split(';').forEach(cookie => {
      let [name, value] = cookie.trim().split('=');
      if (name === "csrftoken") csrftoken = value;
  });
  return csrftoken;
}

// --- Live View ---
function updateStreamStatus(active) {
  const el = document.getElementById("stream-status");
  const text = document.getElementById("stream-status-text");
  if (!el || !text) return;
  if (active) {
    el.classList.add("studio-stream-status--active");
    text.textContent = "Streaming";
  } else {
    el.classList.remove("studio-stream-status--active");
    text.textContent = "Idle";
  }
}

function startLiveView(url = WEBCAM_STREAM_URL, retries = 3) {
  if (isLiveViewActive || retries <= 0) return;
  $("#live-view-img").attr("src", url).css("display", "block");
  $("#live-view-img-placeholder").css("display", "none");
  lastFrameTime = Date.now();
  $("#live-view-img").on("error", function() {
    showAlert(`Failed to start live view, ${retries} retries left...`, "warning");
    $("#live-view-img").attr("src", "").css("display", "none");
    $("#live-view-img-placeholder").css("display", "flex");
    isLiveViewActive = false;
    updateStreamStatus(false);
    $("#live-view-container").removeClass("active");
    setTimeout(() => startLiveView(url, retries - 1), 2000);
    $("#live-view-img").off("error load");
  });
  $("#live-view-img").on("load", function() {
    isLiveViewActive = true;
    showAlert("Live view started successfully.", "success");
    updateStreamStatus(true);
    $("#live-view-container").addClass("active");
    monitorLiveView();
    $("#live-view-img").off("error load");
  });
}

function stopLiveView(callback) {
  if (!isLiveViewActive) {
    if (callback) callback();
    return;
  }
  $("#live-view-img").attr("src", "").css("display", "none");
  $("#live-view-img-placeholder").css("display", "flex");
  isLiveViewActive = false;
  updateStreamStatus(false);
  $("#live-view-container").removeClass("active");
  showAlert("Live view stopped.", "info");
  setTimeout(() => callback && callback(), 1000);
}

function monitorLiveView() {
  const checkInterval = setInterval(() => {
    if (!isLiveViewActive) {
      clearInterval(checkInterval);
      return;
    }
    const currentTime = Date.now();
    if (currentTime - lastFrameTime > 10000 && currentTime - lastAlertTime > 30000) {
      showAlert("Live view stream is lagging. Please check connection or restart.", "warning");
      lastAlertTime = currentTime;
    }
  }, 1000);
  $("#live-view-img").on("load", () => {
    lastFrameTime = Date.now();
  });
}

// --- Segmented Camera Switch ---
function isDSLR() {
  return $("#switch-dslr").hasClass("active");
}

$("#switch-webcam").on("click", function() {
  if ($(this).hasClass("active")) return;
  $(this).addClass("active");
  $("#switch-dslr").removeClass("active");
  stopLiveView(() => {
    startLiveView(WEBCAM_STREAM_URL);
  });
});

$("#switch-dslr").on("click", function() {
  if ($(this).hasClass("active")) return;
  $(this).addClass("active");
  $("#switch-webcam").removeClass("active");
  stopLiveView(() => {
    startLiveView(DSLR_STREAM_URL);
  });
});

// --- Light Status ---
function fetchLightStatus() {
  $.ajax({
    url: '/api/v1/camera-status/light-status/',
    type: 'GET',
    success: function(response) {
      if (response.success) {
        const tbody = $("#light-status-table").empty();
        response.data.forEach(light => {
          const indicatorClass = light.is_on ? 'on' : 'off';
          const indicatorText = light.is_on ? 'On' : 'Off';
          tbody.append(`
            <tr>
              <td>${light.pin_number}</td>
              <td>
                <span class="studio-light-indicator ${indicatorClass}">
                  <span class="studio-light-indicator__dot"></span>
                  ${indicatorText}
                </span>
              </td>
              <td>
                <button class="studio-btn studio-btn--${light.is_on ? 'red' : 'green'} toggle-light" style="padding: 4px 10px; font-size: 11px;" data-id="${light.id}" data-action="${light.is_on ? 'off' : 'on'}">
                  ${light.is_on ? 'Turn Off' : 'Turn On'}
                </button>
              </td>
            </tr>
          `);
          // Update top light button if this is pin 24
          if (light.pin_number === 24) {
            topLightId = light.id;
            const button = $("#toggle-top-light");
            button.removeClass('studio-btn--muted studio-btn--green studio-btn--red')
                  .addClass(light.is_on ? 'studio-btn--red' : 'studio-btn--green')
                  .attr('data-action', light.is_on ? 'off' : 'on')
                  .attr('data-id', light.id)
                  .html(`<span class="kbd-hint">5</span> ${light.is_on ? 'Turn Off' : 'Top Light'}`)
                  .prop('disabled', false);
          }
        });
        // If pin 24 is not found, disable the top light button
        if (!response.data.some(light => light.pin_number === 24)) {
          $("#toggle-top-light").prop('disabled', true)
                               .removeClass('studio-btn--green studio-btn--red')
                               .addClass('studio-btn--muted')
                               .html('<span class="kbd-hint">5</span> Unavailable');
          showAlert("Top light (pin 24) not found in light status", "warning");
        }
      } else {
        showAlert(response.msg, "danger");
        $("#toggle-top-light").prop('disabled', true)
                             .removeClass('studio-btn--green studio-btn--red')
                             .addClass('studio-btn--muted')
                             .html('<span class="kbd-hint">5</span> Unavailable');
      }
    },
    error: function(xhr) {
      showAlert("Failed to fetch light status", "danger");
      $("#toggle-top-light").prop('disabled', true)
                           .removeClass('studio-btn--green studio-btn--red')
                           .addClass('studio-btn--muted')
                           .html('<span class="kbd-hint">5</span> Unavailable');
    }
  });
}

$(document).on("click", ".toggle-light", function() {
  const button = $(this);
  const lightId = button.data("id");
  const action = button.data("action");
  button.prop("disabled", true).addClass("processing");
  const originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span>');

  $.ajax({
    url: `/api/v1/camera-status/lights/${action}/${lightId}/`,
    method: "POST",
    headers: { "X-CSRFToken": getCSRFToken() },
    success: function(response) {
      if (response.success) {
        showAlert(response.msg, "success");
        fetchLightStatus();
      } else {
        showAlert(response.msg, "danger");
      }
    },
    error: function(xhr) {
      showAlert(`Error toggling light: ${xhr.responseText}`, "danger");
    },
    complete: function() {
      button.prop("disabled", false).removeClass("processing");
      button.html(originalText);
    }
  });
});

$("#refresh-lights").on("click", fetchLightStatus);

// --- Config Functions ---
function fetchConfigs() {
  $.get('/api/v1/camera-status/camera-configs/', function(response) {
    $.get('/api/v1/get-user-preferences/', function(prefResponse) {
      applyUserPreferences(response.data, prefResponse.preferences);
      renderCustomizationOptions(response.data, prefResponse.preferences);
    });
  }).fail(() => showAlert("Error fetching configurations", "danger"));
}

function applyUserPreferences(configs, preferences) {
  let container = $("#config-list").empty();
  let prefMap = {};
  preferences.forEach(pref => prefMap[pref.config_name] = pref);

  configs.forEach(config => {
    let pref = prefMap[config.name];
    if (!pref || !pref.is_active) return;

    let inputHtml = generateInput(config, pref.display_type);
    container.append(`
      <div class="form-group config-group">
        <label for="${config.name}">${config.label} (${config.name})</label>
        ${inputHtml}
        <button class="btn btn-sm btn-success mt-2 update-config" data-config="${config.name}">Update</button>
      </div>
    `);
  });
}

function generateInput(config, displayType) {
  if (displayType === "slider" && config.range) {
    return `<input type="range" class="form-control" id="${config.name}" value="${config.value}" min="${config.range[0]}" max="${config.range[config.range.length - 1]}">`;
  } else if (displayType === "dropdown" && config.range) {
    return `<select class="form-control" id="${config.name}">${config.range.map(choice => `<option value="${choice}" ${choice == config.value ? 'selected' : ''}>${choice}</option>`)}</select>`;
  } else {
    return `<input type="text" class="form-control" id="${config.name}" value="${config.value}">`;
  }
}

function renderCustomizationOptions(configs, preferences) {
  let container = $("#config-customization").empty();
  configs.forEach(config => {
    let pref = preferences.find(p => p.config_name === config.name) || { display_type: "text", is_active: true };
    container.append(`
      <div class="form-group">
        <label>${config.label} (${config.name})</label>
        <select class="form-control config-display-type" data-config="${config.name}">
          <option value="slider" ${pref.display_type === 'slider' ? 'selected' : ''}>Slider</option>
          <option value="dropdown" ${pref.display_type === 'dropdown' ? 'selected' : ''}>Dropdown</option>
          <option value="text" ${pref.display_type === 'text' ? 'selected' : ''}>Text</option>
        </select>
        <input type="checkbox" class="config-active" data-config="${config.name}" ${pref.is_active ? 'checked' : ''}> Show
      </div>
    `);
  });
  container.append('<button id="save-preferences" class="btn btn-success mt-3">Save Preferences</button>');
}

$(document).on("click", ".update-config", function() {
  let configName = $(this).data("config");
  let newValue = $("#" + configName).val();

  $.post("/api/set-camera-config-test/", JSON.stringify({ param_name: configName, param_value: newValue }), function() {
    showAlert(`Updated ${configName} successfully`, "success");
  }).fail(() => showAlert(`Error updating ${configName}`, "danger"));
});

$(document).on("click", "#save-all", function() {
  let batchData = [];
  $("#config-list .form-control").each(function() {
    let configName = $(this).attr("id");
    let newValue = $(this).val();
    batchData.push({ param_name: configName, param_value: newValue });
  });

  $.post("/api/batch-set-camera-config-test/", JSON.stringify({ request: batchData }), function() {
    showAlert("Batch update successful", "success");
  }).fail(() => showAlert("Error performing batch update", "danger"));
});

$(document).on("click", "#toggle-customization", function() {
  $("#config-customization").toggleClass("hidden");
});

$(document).on("click", "#save-preferences", function() {
  let preferences = [];
  $(".config-display-type").each(function() {
    let configName = $(this).data("config");
    let displayType = $(this).val();
    let isActive = $(`.config-active[data-config="${configName}"]`).prop("checked");

    preferences.push({ config_name: configName, display_type: displayType, is_active: isActive });
  });

  $.post("/api/save-user-preferences-test/", JSON.stringify({ preferences: preferences }), function() {
    showAlert("Preferences saved successfully", "success");
  }).fail(() => showAlert("Error saving preferences", "danger"));
});

$("#config-search").on("keyup", function() {
  let query = $(this).val().toLowerCase();
  $(".config-group").each(function() {
    $(this).toggle($(this).text().toLowerCase().indexOf(query) > -1);
  });
});

function resetSearch() {
  $("#config-search").val("");
  $(".config-group").show();
}

// --- Button Processing Helper ---
function withProcessing(button, ajaxOpts) {
  button.prop("disabled", true).addClass("processing");
  const originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span>');

  const origComplete = ajaxOpts.complete;
  ajaxOpts.complete = function() {
    button.prop("disabled", false).removeClass("processing");
    button.html(originalText);
    if (origComplete) origComplete.apply(this, arguments);
  };

  $.ajax(ajaxOpts);
}

// --- Capture Handlers ---
$(document).on("click", "#capture-batch", function() {
  let button = $(this);
  const isWebcam = !isDSLR();
  const callback = () => {
    withProcessing(button, {
      url: "/api/v1/capture-batch-test",
      method: "POST",
      contentType: "application/json",
      headers: { "X-CSRFToken": getCSRFToken() },
      data: JSON.stringify({"mount_point": "/mnt/synology", "is_webcam": isWebcam}),
      success: function(response) {
        $("#capture-response").html(`<div class="alert alert-info">Capture Response: ${JSON.stringify(response)}</div>`);
      },
      error: function(xhr) {
        showAlert(`Error capturing batch image: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        const currentUrl = isDSLR() ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
        if (!isWebcam) startLiveView(currentUrl);
      }
    });
  };

  if (isWebcam) {
    callback();
  } else {
    stopLiveView(callback);
  }
});

function disableButtons() {
  $("button").prop("disabled", true);
}

function enableButtons() {
  $("button").prop("disabled", false);
}

$(document).on("click", "#capture-label", function() {
  let button = $(this);
  const isWebcam = !isDSLR();
  const callback = () => {
    withProcessing(button, {
      url: "/api/v1/capture-label-test",
      method: "POST",
      contentType: "application/json",
      headers: { "X-CSRFToken": getCSRFToken() },
      data: JSON.stringify({"mount_point": "/mnt/synology", "is_webcam": isWebcam}),
      success: function(response) {
        $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
      },
      error: function(xhr) {
        showAlert(`Error capturing label image: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        const currentUrl = isDSLR() ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
        if (!isWebcam) startLiveView(currentUrl);
      }
    });
  };

  if (isWebcam) {
    callback();
  } else {
    stopLiveView(callback);
  }
});

$(document).on("click", "#capture-sheer", function() {
  let button = $(this);
  const isWebcam = !isDSLR();
  const callback = () => {
    withProcessing(button, {
      url: "/api/v1/capture-sheer-test",
      method: "POST",
      contentType: "application/json",
      headers: { "X-CSRFToken": getCSRFToken() },
      data: JSON.stringify({"mount_point": "/mnt/synology", "is_webcam": isWebcam}),
      success: function(response) {
        $("#capture-response").html(`<div class="alert alert-info">Capture Sheer Response: ${JSON.stringify(response)}</div>`);
      },
      error: function(xhr) {
        showAlert(`Error capturing sheer image: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        const currentUrl = isDSLR() ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
        if (!isWebcam) startLiveView(currentUrl);
      }
    });
  };

  if (isWebcam) {
    callback();
  } else {
    stopLiveView(callback);
  }
});

function startCountdown(seconds, callback) {
  let countdownDiv = $("#countdown-timer");
  countdownDiv.html(`Starting batch execution in ${seconds} seconds...`);

  let countdown = setInterval(function() {
    seconds--;
    countdownDiv.html(`Starting batch execution in ${seconds} seconds...`);
    if (seconds <= 0) {
      clearInterval(countdown);
      countdownDiv.html("");
      if (callback) callback();
    }
  }, 1000);
}

$(document).on("click", "#execute-commands", function() {
  let button = $(this);
  const isWebcam = !isDSLR();
  const callback = () => {
    withProcessing(button, {
      url: "/api/v1/execute-camera-commands/",
      method: "POST",
      contentType: "application/json",
      headers: { "X-CSRFToken": getCSRFToken() },
      data: JSON.stringify({"is_webcam": isWebcam}),
      success: function(response) {
        $("#capture-response").html(`<div class="alert alert-info">Execute Commands Response: ${JSON.stringify(response)}</div>`);
        showAlert(response.msg, "success");
      },
      error: function(xhr) {
        showAlert(`Error executing camera commands: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        const currentUrl = isDSLR() ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
        if (!isWebcam) startLiveView(currentUrl);
      }
    });
  };

  if (isWebcam) {
    callback();
  } else {
    stopLiveView(callback);
  }
});

// --- Keyboard Shortcuts with Kbd Feedback ---
$(document).keydown(function(event) {
  let keyMap = { 49: "1", 50: "2", 52: "4", 53: "5", 54: "6" };
  let btnMap = { 49: "#capture-label", 50: "#capture-batch", 52: "#capture-sheer", 53: "#toggle-top-light", 54: "#execute-commands" };
  let key = keyMap[event.which];
  let btnId = btnMap[event.which];

  if (key && btnId) {
    // Flash the kbd-hint
    const hint = $(btnId).find(".kbd-hint");
    hint.addClass("kbd-active");
    setTimeout(() => hint.removeClass("kbd-active"), 200);
  }

  if (event.which === 49) {
    $("#capture-label").trigger("click");
  } else if (event.which === 50) {
    $("#capture-batch").trigger("click");
  } else if (event.which === 52) {
    $("#capture-sheer").trigger("click");
  } else if (event.which === 54) {
    $("#execute-commands").trigger("click");
  }
  // Key 5 handled by toggleTopLight below
});

$(document).ready(function() {
  let inactivityTimeout;
  const INACTIVITY_LIMIT = 300000; // 5 minutes in milliseconds

  startLiveView(WEBCAM_STREAM_URL);

  function resetInactivityTimer() {
    clearTimeout(inactivityTimeout);
    sendActivityPing();
    inactivityTimeout = setTimeout(turnOffAllLights, INACTIVITY_LIMIT);
  }

  let lastActivitySent = 0;
  function sendActivityPing() {
    const now = Date.now();
    if (now - lastActivitySent < 10000) return;
    lastActivitySent = now;

    $.ajax({
      url: "/api/v1/user-activity/",
      method: "POST",
      headers: {
        "X-CSRFToken": getCSRFToken()
      }
    });
  }

  function turnOffAllLights() {
    $.ajax({
      url: '/api/v1/camera-status/lights/off-all/',
      method: 'POST',
      headers: { 'X-CSRFToken': getCSRFToken() },
      success: function(response) {
        if (response.success) {
          showAlert('All lights turned off due to inactivity.', 'info');
          fetchLightStatus();
        } else {
          showAlert('Failed to turn off all lights: ' + response.msg, 'danger');
        }
      },
      error: function(xhr) {
        showAlert('Error turning off all lights: ' + xhr.responseText, 'danger');
      }
    });
  }

  $(document).on('click keydown', resetInactivityTimer);
  resetInactivityTimer();

  function toggleTopLight() {
    const button = $("#toggle-top-light");
    const currentAction = button.data("action");
    const lightId = button.data("id");

    if (!currentAction || (currentAction === "on" && !lightId)) {
      showAlert("Top light is not available", "danger");
      return;
    }

    button.prop("disabled", true).addClass("processing");
    button.html('<span class="spinner-border spinner-border-sm"></span>');

    let url, newAction, newClass, newText;

    if (currentAction === "on") {
      url = `/api/v1/camera-status/lights/on/${lightId}/`;
      newAction = "off";
      newClass = "studio-btn--red";
      newText = '<span class="kbd-hint">5</span> Turn Off';
    } else {
      url = `/api/v1/camera-status/lights/off-all/`;
      newAction = "on";
      newClass = "studio-btn--green";
      newText = '<span class="kbd-hint">5</span> Top Light';
    }

    $.ajax({
      url: url,
      method: "POST",
      headers: { "X-CSRFToken": getCSRFToken() },
      success: function(response) {
        if (response.success) {
          showAlert(response.msg || "Light toggled.", "success");

          if (currentAction === "off") {
            fetchLightStatus();
          }

          button.removeClass("studio-btn--muted studio-btn--green studio-btn--red")
                .addClass(newClass)
                .attr("data-action", newAction)
                .html(newText);
        } else {
          showAlert(response.msg || "Error occurred", "danger");
        }
      },
      error: function(xhr) {
        showAlert(`Error: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        button.prop("disabled", false).removeClass("processing");
      }
    });
  }

  $("#toggle-top-light").click(toggleTopLight);

  $(document).keydown(function(event) {
    if (event.which === 53) { // Key "5"
      toggleTopLight();
    }
  });

  // --- Camera Settings Readout with Flash ---
  function fetchCameraSettings() {
    $.ajax({
      url: '/api/v1/camera-status/camera-configs/',
      type: 'GET',
      success: function(response) {
        let settings = response.data;
        if (settings && settings.length) {
          settings.forEach(setting => {
            let el = null;
            switch (setting.name) {
              case "iso":
                el = $("#iso");
                break;
              case "colortemperature":
                el = $("#color-temp");
                break;
              case "5007":
                el = $("#aperture");
                break;
              case "shutterspeed":
                el = $("#shutter-speed");
                break;
              case "focusmode":
                el = $("#focus-mode");
                break;
            }
            if (el && el.length) {
              const newVal = setting.value || '—';
              if (el.text() !== newVal) {
                el.text(newVal);
                // Flash the readout
                el.addClass("updated");
                setTimeout(() => el.removeClass("updated"), 600);
              }
            }
          });
        }
        startLiveView(WEBCAM_STREAM_URL);
      },
      error: function() {
        showAlert("Failed to fetch camera settings", "danger");
        startLiveView(WEBCAM_STREAM_URL);
      }
    });
  }

  //fetchCameraSettings();
  //setInterval(fetchCameraSettings, 2000);
  fetchLightStatus();
  setInterval(fetchLightStatus, 30000);
});
