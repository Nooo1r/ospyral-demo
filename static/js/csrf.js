(function () {
  function getCookie(name) {
    const v = (`; ${document.cookie}`).match(`;\\s*${name}=([^;]+)`);
    return v ? v[1] : null;
  }
  window.CSRF = getCookie('csrftoken');
})();
