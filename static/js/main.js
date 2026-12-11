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

document.addEventListener('DOMContentLoaded', function () {
  var bar = document.querySelector('.topbar');
  window.addEventListener('scroll', function () { bar.classList.toggle('scrolled', window.scrollY > 10); });
  if (!('IntersectionObserver' in window)) return;
  var io = new IntersectionObserver(function (items) {
    items.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add('in');
      io.unobserve(e.target);
      // drop the classes afterwards so hover effects keep working
      setTimeout(function () { e.target.classList.remove('reveal', 'in'); }, 700);
    });
  });
  document.querySelectorAll('.feature-card, .editorial-card:not(.featured-slide), .book-card, .editorial-list-card, .steps li, .membership-banner, .panel').forEach(function (el) {
    el.classList.add('reveal');
    io.observe(el);
  });
});

// label each cell so tables can stack as cards on phones
document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('table').forEach(function (t) {
    var heads = t.querySelectorAll('thead th');
    if (!heads.length) return;
    t.classList.add('stack');
    t.querySelectorAll('tbody tr').forEach(function (r) {
      Array.from(r.cells).forEach(function (c, i) { c.dataset.label = heads[i] ? heads[i].textContent.trim() : ''; });
    });
  });
});
