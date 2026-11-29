/* Business > Technology dropdown in the top nav. Hover and keyboard focus open it on desktop; tap the caret on touch. */
(function () {
  var dd = document.querySelector('.nav-dd');
  if (!dd) return;
  var btn = dd.querySelector('.nav-dd-toggle');
  var menu = dd.querySelector('.nav-dd-menu');
  function place() {
    menu.style.setProperty('--dd-shift', '0px');
    var r = menu.getBoundingClientRect();
    var vw = document.documentElement.clientWidth, pad = 8, shift = 0;
    if (r.left < pad) shift = pad - r.left;
    else if (r.right > vw - pad) shift = vw - pad - r.right;
    menu.style.setProperty('--dd-shift', shift + 'px');
  }
  function set(open) {
    dd.classList.toggle('open', open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) place();
  }
  btn.addEventListener('click', function (e) { e.preventDefault(); set(!dd.classList.contains('open')); });
  dd.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') set(true); });
  dd.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') set(false); });
  dd.addEventListener('focusin', function (e) {
    if (e.target.matches && e.target.matches(':focus-visible')) set(true);
  });
  dd.addEventListener('focusout', function (e) { if (!dd.contains(e.relatedTarget)) set(false); });
  document.addEventListener('click', function (e) { if (!dd.contains(e.target)) set(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && dd.classList.contains('open')) { set(false); btn.focus(); }
  });
  window.addEventListener('resize', function () { if (dd.classList.contains('open')) place(); });
})();
