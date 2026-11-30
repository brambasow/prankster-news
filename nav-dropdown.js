/* Business > Technology dropdown in the top nav.
   Desktop and mobile use the same items and the same dropdown. On /tech the
   visible label reads Technology; on /business it reads Business. */
(function () {
  var mq = window.matchMedia("(max-width: 700px)");
  function isMobileNav() { return mq.matches; }

  var header = document.querySelector(".site-header");
  var nav = header && header.querySelector("nav");
  var dd = document.querySelector(".nav-dd");
  var btn = dd && dd.querySelector(".nav-dd-toggle");
  var menu = dd && dd.querySelector(".nav-dd-menu");
  var label = dd && dd.querySelector(":scope > a");

  function pageKind() {
    var path = (location.pathname || "/").replace(/\/+$/, "") || "/";
    if (path.slice(-5) === ".html") path = path.slice(0, -5);
    if (path === "/tech") return "tech";
    if (path === "/business") return "business";
    return "";
  }

  function syncLabel() {
    if (!dd || !label || !menu) return;
    var kind = pageKind();
    menu.querySelectorAll("a").forEach(function (a) { a.classList.remove("active"); });
    if (kind === "tech") {
      label.textContent = "Technology";
      label.setAttribute("href", "/tech");
      label.classList.add("active");
      var tech = menu.querySelector('a[href="/tech"], a[href="/tech.html"]');
      if (tech) tech.classList.add("active");
    } else if (kind === "business") {
      label.textContent = "Business";
      label.setAttribute("href", "/business");
      label.classList.add("active");
      var biz = menu.querySelector('a[href="/business"], a[href="/business.html"]');
      if (biz) biz.classList.add("active");
    } else {
      label.textContent = "Business";
      label.setAttribute("href", "/business");
      label.classList.remove("active");
    }
  }

  function place() {
    if (!menu || !dd) return;
    if (isMobileNav()) {
      var anchor = (btn || label || dd).getBoundingClientRect();
      menu.style.position = "fixed";
      menu.style.transform = "none";
      menu.style.right = "auto";
      menu.style.top = Math.round(anchor.bottom) + "px";
      menu.style.left = "0px";
      var mw = menu.offsetWidth || 160;
      var left = anchor.left + anchor.width / 2 - mw / 2;
      var pad = 8;
      left = Math.max(pad, Math.min(left, window.innerWidth - mw - pad));
      menu.style.left = Math.round(left) + "px";
    } else {
      menu.style.position = "";
      menu.style.top = "";
      menu.style.left = "";
      menu.style.right = "";
      menu.style.transform = "";
      menu.style.setProperty("--dd-shift", "0px");
      var r = menu.getBoundingClientRect();
      var vw = document.documentElement.clientWidth, pad = 8, shift = 0;
      if (r.left < pad) shift = pad - r.left;
      else if (r.right > vw - pad) shift = vw - pad - r.right;
      menu.style.setProperty("--dd-shift", shift + "px");
    }
  }

  function set(open) {
    if (!dd || !btn) return;
    dd.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) place();
    else if (menu) {
      menu.style.position = "";
      menu.style.top = "";
      menu.style.left = "";
      menu.style.right = "";
      menu.style.transform = "";
    }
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
    syncLabel();
    if (!nav || !isMobileNav()) {
      updateFade();
      return;
    }
    var active = (dd && dd.querySelector(":scope > a.active")) || nav.querySelector("a.active");
    if (active && active.scrollIntoView) {
      active.scrollIntoView({ inline: "center", block: "nearest", behavior: "instant" });
    }
    updateFade();
  }

  if (btn && dd) {
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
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
    nav.addEventListener("scroll", function () {
      updateFade();
      if (dd && dd.classList.contains("open") && isMobileNav()) place();
    }, { passive: true });
  }
  window.addEventListener("resize", function () {
    if (dd && dd.classList.contains("open")) place();
    scrollActiveIntoView();
  });
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", scrollActiveIntoView);
  } else {
    scrollActiveIntoView();
  }
})();
