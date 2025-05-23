let originalConfigs = {};
let isLiveViewActive = false;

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
        });
      } else {
        showAlert(response.msg, "danger");
      }
    },
    error: function() {
      showAlert("Failed to fetch light status", "danger");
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
        fetchLightStatus(); // Refresh table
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

  $.ajax({
    url: "/api/v1/capture-batch-test",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({"mount_point": "/mnt/synology"}),
    success: function(response) {
      $("#capture-response").html(`<div class="alert alert-info">Capture Response: ${JSON.stringify(response)}</div>`);
    },
    error: function(xhr) {
      showAlert(`Error capturing batch image: ${xhr.responseText}`, "danger");
    },
    complete: function() {
      button.prop("disabled", false);
      button.html(originalText);
    }
  });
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

  $.ajax({
    url: "/api/v1/capture-label-test",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({"mount_point": "/mnt/synology"}),
    success: function(response) {
      $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
    },
    error: function(xhr) {
      showAlert(`Error capturing label image: ${xhr.responseText}`, "danger");
    },
    complete: function() {
      button.prop("disabled", false);
      button.html(originalText);
    }
  });
});

function captureSheer() {
  let button = $("#capture-sheer");
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Capturing sheer...');

  $.ajax({
    url: "/api/v1/capture-sheer-test",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({"mount_point": "/mnt/synology"}),
    success: function(response) {
      $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
    },
    error: function(xhr) {
      showAlert(`Error capturing label image: ${xhr.responseText}`, "danger");
    },
    complete: function() {
      button.prop("disabled", false);
      button.html(originalText);
    }
  });
}

function captureBatch() {
  let button = $("#capture-batch");
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Capturing...');

  $.ajax({
    url: "/api/v1/capture-batch-test",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({"mount_point": "/mnt/synology"}),
    success: function(response) {
      $("#capture-response").html(`<div class="alert alert-info">Capture Response: ${JSON.stringify(response)}</div>`);
    },
    error: function(xhr) {
      showAlert(`Error capturing batch image: ${xhr.responseText}`, "danger");
    },
    complete: function() {
      button.prop("disabled", false);
      button.html(originalText);
      enableButtons();
    }
  });
}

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

function captureLabel(callback) {
  let button = $("#capture-label");
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Capturing Label...');

  $.ajax({
    url: "/api/v1/capture-label-test",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({"mount_point": "/mnt/synology"}),
    success: function(response) {
      $("#capture-response").html(`<div class="alert alert-info">Capture Label Response: ${JSON.stringify(response)}</div>`);
      if (callback) callback();
    },
    error: function(xhr) {
      showAlert(`Error capturing label image: ${xhr.responseText}`, "danger");
      enableButtons();
    },
    complete: function() {
      button.prop("disabled", false);
      button.html(originalText);
    }
  });
}

$("#capture-label").on("click", function() {
  captureLabel();
});

$("#capture-batch").on("click", function() {
  captureBatch();
});

$("#capture-sheer").on("click", function() {
  captureSheer();
});

$(document).on("click", "#execute-commands", function() {
  let button = $(this);
  button.prop("disabled", true);
  let originalText = button.html();
  button.html('<span class="spinner-border spinner-border-sm"></span> Executing...');

  $.ajax({
    url: "/api/v1/execute-camera-commands/",
    method: "POST",
    contentType: "application/json",
    headers: { "X-CSRFToken": getCSRFToken() },
    data: JSON.stringify({}),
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
    }
  });
});

$(document).on("click", "#live-view", function() {
  let button = $(this);
  if (isLiveViewActive) {
    // Stop live view
    button.prop("disabled", true);
    button.html('<span class="spinner-border spinner-border-sm"></span> Stopping...');

    $.ajax({
      url: "/api/v1/live-view/",
      method: "DELETE",
      headers: { "X-CSRFToken": getCSRFToken() },
      success: function(response) {
        isLiveViewActive = false;
        button.html('<span class="btn-label">7</span> Start Live View');
        $("#live-view-video").attr("src", "");
        $("#liveViewModal").modal("hide");
        showAlert(response.msg, "success");
      },
      error: function(xhr) {
        showAlert(`Error stopping live view: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        button.prop("disabled", false);
      }
    });
  } else {
    // Start live view
    button.prop("disabled", true);
    button.html('<span class="spinner-border spinner-border-sm"></span> Starting...');

    $.ajax({
      url: "/api/v1/live-view/",
      method: "POST",
      contentType: "application/json",
      headers: { "X-CSRFToken": getCSRFToken() },
      data: JSON.stringify({}),
      success: function(response) {
        isLiveViewActive = true;
        button.html('<span class="btn-label">7</span> Stop Live View');
        $("#live-view-video").attr("src", response.data.live_view_url);
        $("#liveViewModal").modal("show");
        showAlert(response.msg, "success");
      },
      error: function(xhr) {
        showAlert(`Error starting live view: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        button.prop("disabled", false);
      }
    });
  }
});

$(document).on("click", "#stop-live-view", function() {
  if (isLiveViewActive) {
    $("#live-view").trigger("click");
  }
});

$(document).keydown(function(event) {
  if (event.which === 49) { // Key "1"
    $("#capture-label").trigger("click");
  } else if (event.which === 50) { // Key "2"
    $("#capture-batch").trigger("click");
  } else if (event.which === 51) { // Key "3"
    $("#capture-sheer").trigger("click");
  } else if (event.which === 52) { // Key "4"
    $("#toggle-top-light").trigger("click");
  } else if (event.which === 54) { // Key "6"
    $("#execute-commands").trigger("click");
  } else if (event.which === 55) { // Key "7"
    $("#live-view").trigger("click");
  }
});

$(document).ready(function() {
  let lightOn = false;

  function toggleTopLight() {
    let button = $("#toggle-top-light");
    let action = lightOn ? "off" : "on";
    let url = `/api/v1/camera-status/lights/${action}/27/`;

    button.prop("disabled", true);
    button.html('<span class="spinner-border spinner-border-sm"></span> Processing...');

    $.ajax({
      url: url,
      method: "POST",
      headers: { "X-CSRFToken": getCSRFToken() },
      success: function() {
        lightOn = !lightOn;
        button.removeClass(lightOn ? "btn-secondary" : "btn-success")
              .addClass(lightOn ? "btn-success" : "btn-secondary")
              .html(`<span class="btn-label">5</span> ${lightOn ? "Turn Off" : "Turn on top light"}`);
        fetchLightStatus();
      },
      error: function(xhr) {
        showAlert(`Error toggling light: ${xhr.responseText}`, "danger");
      },
      complete: function() {
        button.prop("disabled", false);
      }
    });
  }

  $("#toggle-top-light").click(toggleTopLight);

  $(document).keydown(function(event) {
    if (event.which === 52) { // Key "4"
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
      },
      error: function() {
        console.error("Failed to fetch camera settings");
      }
    });
  }

  fetchCameraSettings();
//   setInterval(fetchCameraSettings, 2000);
  fetchLightStatus(); // Initial light status fetch
});
