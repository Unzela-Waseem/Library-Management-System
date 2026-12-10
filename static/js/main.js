document.addEventListener('DOMContentLoaded', function () {
  var menuBtn = document.getElementById('menuBtn');
  if (menuBtn) {
    menuBtn.addEventListener('click', function () {
      var nav = document.querySelector('.topnav');
      if (nav) nav.classList.toggle('open');
      var side = document.getElementById('sidebar');
      if (side) side.classList.toggle('open');
    });
  }
  document.querySelectorAll('form[onsubmit]').forEach(function () {});
});
