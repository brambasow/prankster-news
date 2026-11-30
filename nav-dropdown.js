/* Business > Technology dropdown in the top nav (desktop).
   On mobile the same markup becomes a swipeable section bar (see layout.css). */
(function () {
  var mq = window.matchMedia("(max-width: 700px)");
  function isMobileNav() { return mq.matches; }

  var header = document.querySelector(".site-header");
  var nav = header && header.querySelector("nav");
  var dd = document.querySelector(".nav-dd");
  var btn = dd && dd.querySelector(".nav-dd-toggle");
  var menu = dd && dd.querySelector(".nav-dd-menu");

  function place() {
    if (!menu) return;
    menu.style.setProperty("--dd-shift", "0px");
    var r = menu.getBoundingClientRect();
    var vw = document.documentElement.clientWidth, pad = 8, shift = 0;
    if (r.left < pad) shift = pad - r.left;
    else if (r.right > vw - pad) shift = vw - pad - r.right;
    menu.style.setProperty("--dd-shift", shift + "px");
  }
  function set(open) {
    if (!dd || !btn) return;
    if (isMobileNav()) open = false;
    dd.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) place();
  }

  function updateFade() {
    if (!header || !nav) return;
    if (!isMobileNav()) {
      header.classList.remove("nav-fade-left", "nav-fade-right");
      header.style.removeProperty("--nav-h");
      return;
    }
    header.style.setProperty("--nav-h", nav.getBoundingClientRect().height + "px");
    var atStart = nav.scrollLeft <= 1;
    var atEnd = nav.scrollLeft + nav.clientWidth >= nav.scrollWidth - 1;
    header.classList.toggle("nav-fade-left", !atStart);
    header.classList.toggle("nav-fade-right", !atEnd);
  }

  function scrollActiveIntoView() {
    if (!nav || !isMobileNav()) {
      updateFade();
      return;
    }
    var active = nav.querySelector("a.active");
    if (location.hash.toLowerCase() === "#technology") {
      var tech = nav.querySelector('a[href*="#technology"]');
      if (tech) {
        nav.querySelectorAll("a.active").forEach(function (a) { a.classList.remove("active"); });
        tech.classList.add("active");
        active = tech;
      }
    }
    if (active && active.scrollIntoView) {
      active.scrollIntoView({ inline: "center", block: "nearest", behavior: "instant" });
    }
    updateFade();
  }

  if (btn && dd) {
    btn.addEventListener("click", function (e) {
      if (isMobileNav()) return;
      e.preventDefault();
      set(!dd.classList.contains("open"));
    });
    dd.addEventListener("pointerenter", function (e) { if (!isMobileNav() && e.pointerType === "mouse") set(true); });
    dd.addEventListener("pointerleave", function (e) { if (!isMobileNav() && e.pointerType === "mouse") set(false); });
    dd.addEventListener("focusin", function (e) {
      if (!isMobileNav() && e.target.matches && e.target.matches(":focus-visible")) set(true);
    });
    dd.addEventListener("focusout", function (e) { if (!dd.contains(e.relatedTarget)) set(false); });
    document.addEventListener("click", function (e) { if (!dd.contains(e.target)) set(false); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && dd.classList.contains("open")) { set(false); btn.focus(); }
    });
  }

  if (nav) {
    nav.addEventListener("scroll", updateFade, { passive: true });
  }
  window.addEventListener("resize", function () {
    if (dd && dd.classList.contains("open")) {
      if (isMobileNav()) set(false);
      else place();
    }
    scrollActiveIntoView();
  });
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", scrollActiveIntoView);
  } else {
    scrollActiveIntoView();
  }
})();
