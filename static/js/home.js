const form = document.getElementById("search-form");
const input = document.getElementById("username");
const button = document.getElementById("search-button");
const errorBox = document.getElementById("search-error");
form.addEventListener("submit", event => {
  event.preventDefault();
  const username = input.value.trim().replace(/^@/, "").replace(/^https?:\/\/(www\.)?tiktok\.com\/@/i, "").split("?")[0].replace(/\/$/, "");
  if (!/^[A-Za-z0-9._]{2,24}$/.test(username)) {
    PX.showError(errorBox, "Enter a valid TikTok username (2–24 letters, numbers, dots or underscores).");
    return;
  }
  button.disabled = true;
  button.textContent = "Opening profile…";
  window.location.href = `/profile/${encodeURIComponent(username)}`;
});
