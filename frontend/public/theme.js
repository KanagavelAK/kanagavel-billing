// Applies the saved light/dark theme before the page draws (no flash). Without a saved
// choice, follows the computer's setting. Kept as a file: the app's security policy
// does not allow inline scripts.
(function () {
  try {
    var saved = localStorage.getItem("kanagavel.theme");
    var dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    if (dark) document.documentElement.classList.add("dark");
  } catch (e) {
    // storage blocked: light theme
  }
})();
