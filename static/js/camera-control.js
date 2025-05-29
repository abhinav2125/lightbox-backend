let originalConfigs = {};
let isLiveViewActive = false;
let lastFrameTime = 0;
let lastAlertTime = 0;
const DSLR_STREAM_URL = "http://192.168.1.211:8080/stream.mjpg";
const WEBCAM_STREAM_URL = "http://192.168.1.211:8081/?action=stream";
let topLightId = null; // Store the ID of the top light (pin 24)

function showAlert(message, type) {
  $("#alert-container").html(`<div class="alert alert-${type}">${message}</div>`);
  setTimeout(() => $(".alert").fadeOut(), 3000);
}

function getCSRFToken() {
  let csrftoken = null;
  document.cookie.split(';').forEach(cookie => {
      let [name, value] = cookie.trim().split('=');
      if (name === "csrftoken") csrftoken = value;
  });
  return csrftoken;
}

function startLiveView(url = WEBCAM_STREAM_URL, retries = 3) {
  if (isLiveViewActive || retries <= 0) return;
  $("#live-view-img").attr("src", url).css("display", "inline-block");
  $("#live-view-img-placeholder").css("display", "none");
  lastFrameTime = Date.now();
  $("#live-view-img").on("error", function() {
    showAlert(`Failed to start live view at ${url}, ${retries} retries left...`, "warning");
    $("#live-view-img").attr("src", "").css("display", "none");
    $("#live-view-img-placeholder").css("display", "block");
    isLiveViewActive = false;
    setTimeout(() => startLiveView(url, retries - 1), 2000);
    $("#live-view-img").off("error load");
  });
  $("#live-view-img").on("load", function() {
    isLiveViewActive = true;
    showAlert("Live view started successfully.", "success");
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
  $("#live-view-img-placeholder").css("display", "block");
  isLiveViewActive = false;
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

$("#cameraSwitch").on("change", function() {
  stopLiveView(() => {
    if ($(this).is(":checked")) {
      $("#switchLabel").text("DSLR Live View");
      startLiveView(DSLR_STREAM_URL);
    } else {
      $("#switchLabel").text("Webcam Live View");
      startLiveView(WEBCAM_STREAM_URL);
    }
  });
});

function fetchLightStatus() {
  $.ajax({
    url: '/api/v1/camera-status/light-status/',
    type: 'GET',
    success: function(response) {
      if (response.success) {
        const tbody = $("#light-status-table").empty();
        response.data.forEach(light => {
          tbody.append(`
            <tr>
              <td>${light.pin_number}</td>
              <td>${light.is_on ? '<span class="badge badge-success">On</span>' : '<span class="badge badge-danger">Off</span>'}</td>
              <td>
                <button class="btn btn-sm ${light.is_on ? 'btn-danger' : 'btn-success'} toggle-light" data-id="${light.id}" data-action="${light.is_on ? 'off' : 'on'}">
                  ${light.is_on ? 'Turn Off' : 'Turn On'}
                </button>
              </td>
            </tr>
          `);
          // Update top light button if this is pin 24
          if (light.pin_number === 24) {
            console.log(response);
            topLightId = light.id;
            const button = $("#toggle-top-light");
            console.log(`Updating top light button: pin=24, is_on=${light.is_on}, class=${light.is_on ? 'btn-danger' : 'btn-success'}`);
            button.removeClass('btn-success btn-danger btn-secondary')
                  .addClass(light.is_on ? 'btn-danger' : 'btn-success')
                  .attr('data-action', light.is_on ? 'off' : 'on')
                  .attr('data-id', light.id)
                  .html(`<span class="btn-label">5</span> ${light.is_on ? 'Turn Off' : 'Turn on top light'}`)
                  .prop('disabled', false);
          }
        });
        // If pin 24 is not found, disable the top light button
        if (!response.data.some(light => light.pin_number === 24)) {
          console.log("Top light (pin 24) not found in response");
          $("#toggle-top-light").prop('disabled', true)
                               .removeClass('btn-success btn-danger')
                               .addClass('btn-secondary')
                               .html('<span class="btn-label">5</span> Top light unavailable');
          showAlert("Top light (pin 24) not found in light status", "warning");
        }
      } else {
        console.log("Light status API failed:", response.msg);
        showAlert(response.msg, "danger");
        $("#toggle-top-light").prop('disabled', true)
                             .removeClass('btn-success btn-danger')
                             .addClass('btn-secondary')
                             .html('<span class="btn-label">5</span> Top light unavailable');
      }
    },
    error: function(xhr) {
      console.log("Error fetching light status:", xhr.responseText);
      showAlert("Failed to fetch light status", "danger");
      $("#toggle-top-light").prop('disabled', true)
                           .removeClass('btn-success btn-danger')
                           .addClass('btn-secondary')
                           .html('<span class="btn-label">5</span> Top light unavailable');
    }
  });
}

$(document).on("click", ".toggle-light", function() {
  const button = $(this);
  const lightId = button.data("id");
  const action = button.data("action");
  button.prop("disabled", true);
  const originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Processing...');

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
      button.prop("disabled", false);
      button.html(originalText);
    }
  });
});

$("#refresh-lights").on("click", fetchLightStatus);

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

$(document).on("click", "#capture-batch", function() {
  let button = $(this);
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Capturing...');

  const isWebcam = !$("#cameraSwitch").is(":checked");
  const callback = () => {
    $.ajax({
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
        button.prop("disabled", false);
        button.html(originalText);
        const currentUrl = $("#cameraSwitch").is(":checked") ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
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
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Capturing Label...');

  const isWebcam = !$("#cameraSwitch").is(":checked");
  const callback = () => {
    $.ajax({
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
        button.prop("disabled", false);
        button.html(originalText);
        const currentUrl = $("#cameraSwitch").is(":checked") ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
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
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Capturing Sheer...');

  const isWebcam = !$("#cameraSwitch").is(":checked");
  const callback = () => {
    $.ajax({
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
        button.prop("disabled", false);
        button.html(originalText);
        const currentUrl = $("#cameraSwitch").is(":checked") ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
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
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Executing...');

  const isWebcam = !$("#cameraSwitch").is(":checked");
  const callback = () => {
    $.ajax({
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
        button.prop("disabled", false);
        button.html(originalText);
        const currentUrl = $("#cameraSwitch").is(":checked") ? DSLR_STREAM_URL : WEBCAM_STREAM_URL;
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

$(document).keydown(function(event) {
  if (event.which === 49) { // Key "1"
    $("#capture-label").trigger("click");
  } else if (event.which === 50) { // Key "2"
    $("#capture-batch").trigger("click");
  } else if (event.which === 52) { // Key "4"
    $("#capture-sheer").trigger("click");
  } else if (event.which === 53) { // Key "5"
    $("#toggle-top-light").trigger("click");
  } else if (event.which === 54) { // Key "6"
    $("#execute-commands").trigger("click");
  }
});

$(document).ready(function() {
  let inactivityTimeout;
  const INACTIVITY_LIMIT = 300000; // 5 minutes in milliseconds

  startLiveView(WEBCAM_STREAM_URL);
  $("#switchLabel").text("Webcam Live View");
  $("#cameraSwitch").prop("checked", false);

  function resetInactivityTimer() {
    console.log("User activity detected");
    clearTimeout(inactivityTimeout);
    sendActivityPing(); // ✅ log activity to backend
    inactivityTimeout = setTimeout(turnOffAllLights, INACTIVITY_LIMIT);
  }
  
let lastActivitySent = 0;
function sendActivityPing() {
  const now = Date.now();
  if (now - lastActivitySent < 10000) return; // limit to 1 ping per 10s
  lastActivitySent = now;

  $.ajax({
    url: "/api/v1/user-activity/",
    method: "POST",
    headers: {
      "X-CSRFToken": getCSRFToken()
    }
  });
}

  // Function to send request to turn off all lights
  function turnOffAllLights() {
    console.log("TURNING OFF ALL LIGHTS");
    $.ajax({
      url: '/api/v1/camera-status/lights/off-all/',
      method: 'POST',
      headers: { 'X-CSRFToken': getCSRFToken() },
      success: function(response) {
        if (response.success) {
          showAlert('All lights turned off due to inactivity.', 'info');
          fetchLightStatus(); // Refresh light status to reflect changes
        } else {
          showAlert('Failed to turn off all lights: ' + response.msg, 'danger');
        }
      },
      error: function(xhr) {
        showAlert('Error turning off all lights: ' + xhr.responseText, 'danger');
      }
    });
  }

  // Event listeners for user activity
  $(document).on('click keydown', resetInactivityTimer);

  // Initial call to start the timer
  resetInactivityTimer();

  // function toggleTopLight() {
  //   const button = $("#toggle-top-light");
  //   const lightId = button.data("id");
  //   const action = button.data("action");
  //   if (!lightId || !action) {
  //     showAlert("Top light is not available", "danger");
  //     return;
  //   }

  //   button.prop("disabled", true);
  //   const originalText = button.html();
  //   button.html('<span class="spinner-border spinner-border-sm"></span> Processing...');

  //   $.ajax({
  //     url: `/api/v1/camera-status/lights/${action}/${lightId}/`,
  //     method: "POST",
  //     headers: { "X-CSRFToken": getCSRFToken() },
  //     success: function(response) {
  //       if (response.success) {
  //         showAlert(response.msg, "success");
  //         fetchLightStatus();
  //       } else {
  //         showAlert(response.msg, "danger");
  //       }
  //     },
  //     error: function(xhr) {
  //       showAlert(`Error toggling light: ${xhr.responseText}`, "danger");
  //     },
  //     complete: function() {
  //       button.prop("disabled", false);
  //       fetchLightStatus(); // Ensure button state is refreshed even if toggle fails
  //     }
  //   });
  // }

  function toggleTopLight() {
    const button = $("#toggle-top-light");
    const currentAction = button.data("action"); // 'on' or 'off'
    const lightId = button.data("id");
  
    if (!currentAction || (currentAction === "on" && !lightId)) {
      showAlert("Top light is not available", "danger");
      return;
    }
  
    button.prop("disabled", true);
    const originalText = button.html();
    button.html('<span class="spinner-border spinner-border-sm"></span> Processing...');
  
    // Determine URL and what new values should be
    let url, newAction, newClass, newText;
  
    if (currentAction === "on") {
      url = `/api/v1/camera-status/lights/on/${lightId}/`;
      newAction = "off";
      newClass = "btn-danger";
      newText = '<span class="btn-label">5</span> Turn Off';
    } else {
      url = `/api/v1/camera-status/lights/off-all/`;
      newAction = "on";
      newClass = "btn-success";
      newText = '<span class="btn-label">5</span> Turn on top light';
    }
  
    $.ajax({
      url: url,
      method: "POST",
      headers: { "X-CSRFToken": getCSRFToken() },
      success: function(response) {
        if (response.success) {
          showAlert(response.msg || "Light toggled.", "success");
  
          if (currentAction === "off") {
            // Re-fetch status so the correct `data-id` gets restored
            fetchLightStatus();
          }
  
          // Update button immediately
          button.removeClass("btn-success btn-danger btn-secondary")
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
        button.prop("disabled", false);
      }
    });
  }
    
  

  $("#toggle-top-light").click(toggleTopLight);

  $(document).keydown(function(event) {
    if (event.which === 53) { // Key "5"
      toggleTopLight();
    }
  });

  function fetchCameraSettings() {
    $.ajax({
      url: '/api/v1/camera-status/camera-configs/',
      type: 'GET',
      success: function(response) {
        let settings = response.data;
        if (settings && settings.length) {
          settings.forEach(setting => {
            switch (setting.name) {
              case "iso":
                $("#iso").text(setting.value || '-');
                break;
              case "colortemperature":
                $("#color-temp").text(setting.value || '-');
                break;
              case "5007":
                $("#aperture").text(setting.value || '-');
                break;
              case "shutterspeed":
                $("#shutter-speed").text(setting.value || '-');
                break;
              case "focusmode":
                $("#focus-mode").text(setting.value || '-');
                break;
            }
          });
        }
        startLiveView(WEBCAM_STREAM_URL);
        $("#switchLabel").text("Webcam Live View");
        $("#cameraSwitch").prop("checked", false);
      },
      error: function() {
        console.error("Failed to fetch camera settings");
        showAlert("Failed to fetch camera settings", "danger");
        startLiveView(WEBCAM_STREAM_URL);
      }
    });
  }

  //fetchCameraSettings();
//   setInterval(fetchCameraSettings, 2000);
  fetchLightStatus(); // Initial light status fetch
  setInterval(fetchLightStatus, 30000); // Fetch light status every 30 seconds to sync with server
});
