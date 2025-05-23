let isLiveViewActive = false;

function showPlaceholder(message) {
  document.getElementById('live-view-placeholder').textContent = message;
  document.getElementById('live-view-placeholder').classList.remove('hidden');
  document.getElementById('live-view-img').classList.add('hidden');
}

function hidePlaceholder() {
  document.getElementById('live-view-placeholder').classList.add('hidden');
  document.getElementById('live-view-img').classList.remove('hidden');
}

function startLiveView(retries = 3) {
  if (isLiveViewActive || retries <= 0) return;

  const liveViewImg = document.getElementById('live-view-img');
  liveViewImg.src = '/stream.mjpg';
  hidePlaceholder();

  liveViewImg.onerror = () => {
    isLiveViewActive = false;
    showPlaceholder(`Failed to load live view. Retrying (${retries - 1} attempts left)...`);
    setTimeout(() => startLiveView(retries - 1), 2000);
    liveViewImg.onerror = null;
    liveViewImg.onload = null;
  };

  liveViewImg.onload = () => {
    isLiveViewActive = true;
    hidePlaceholder();
    liveViewImg.onerror = null;
    liveViewImg.onload = null;
  };
}

document.addEventListener('DOMContentLoaded', () => {
  startLiveView();
});