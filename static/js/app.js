/* 考研资料库 · 交互脚本：主题、抽屉、拖拽上传、提示条 */
(function () {
  "use strict";

  var root = document.documentElement;

  /* ---------------------------------------------------------- 主题切换 */
  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    try { localStorage.setItem("kaoyan-theme", theme); } catch (e) {}
  }

  var themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
  }

  /* ------------------------------------------------------ 上传资料抽屉 */
  var drawer = document.getElementById("uploadDrawer");
  var backdrop = document.getElementById("drawerBackdrop");
  var subjectSelect = document.getElementById("uploadSubject");

  function openDrawer() {
    if (!drawer) return;
    drawer.classList.add("is-open");
    drawer.setAttribute("aria-hidden", "false");
    if (backdrop) backdrop.classList.add("is-open");
    document.body.style.overflow = "hidden";

    // 若当前页面属于某个板块，自动选中它
    var slug = document.body.getAttribute("data-slug");
    if (slug && subjectSelect && !subjectSelect.value) {
      var option = subjectSelect.querySelector('option[data-slug="' + slug + '"]');
      if (option) subjectSelect.value = option.value;
    }
  }

  function closeDrawer() {
    if (!drawer) return;
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
    if (backdrop) backdrop.classList.remove("is-open");
    document.body.style.overflow = "";
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-open-upload]"), function (btn) {
    btn.addEventListener("click", openDrawer);
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-close-drawer]"), function (btn) {
    btn.addEventListener("click", closeDrawer);
  });
  if (backdrop) backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { closeDrawer(); closeSidebar(); }
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      var input = document.querySelector(".search-box input");
      if (input) { event.preventDefault(); input.focus(); input.select(); }
    }
  });

  if (new URLSearchParams(location.search).get("upload") === "1") openDrawer();

  /* ------------------------------------------------------ 移动端侧边栏 */
  var sidebar = document.getElementById("sidebar");
  var sidebarBackdrop = document.getElementById("sidebarBackdrop");
  var menuBtn = document.getElementById("menuBtn");

  function closeSidebar() {
    if (!sidebar) return;
    sidebar.classList.remove("is-open");
    if (sidebarBackdrop) sidebarBackdrop.classList.remove("is-open");
  }
  if (menuBtn) {
    menuBtn.addEventListener("click", function () {
      sidebar.classList.add("is-open");
      if (sidebarBackdrop) sidebarBackdrop.classList.add("is-open");
    });
  }
  if (sidebarBackdrop) sidebarBackdrop.addEventListener("click", closeSidebar);

  /* ---------------------------------------------------------- 筛选自动提交 */
  Array.prototype.forEach.call(document.querySelectorAll("[data-autosubmit]"), function (el) {
    el.addEventListener("change", function () {
      var form = el.closest("form");
      if (form) form.submit();
    });
  });

  /* -------------------------------------------------------- 拖拽上传文件 */
  var dropzone = document.getElementById("dropzone");
  var fileInput = document.getElementById("fileInput");
  var filePicked = document.getElementById("filePicked");

  function describeFiles(files) {
    if (!files || !files.length) { filePicked.textContent = ""; return; }
    if (files.length === 1) {
      filePicked.textContent = "已选择：" + files[0].name;
    } else {
      filePicked.textContent = "已选择 " + files.length + " 个文件，将批量创建资料";
    }
  }

  if (fileInput) {
    fileInput.addEventListener("change", function () { describeFiles(fileInput.files); });
  }
  if (dropzone) {
    ["dragenter", "dragover"].forEach(function (name) {
      dropzone.addEventListener(name, function (event) {
        event.preventDefault();
        dropzone.classList.add("is-drag");
      });
    });
    ["dragleave", "drop"].forEach(function (name) {
      dropzone.addEventListener(name, function (event) {
        event.preventDefault();
        dropzone.classList.remove("is-drag");
      });
    });
    dropzone.addEventListener("drop", function (event) {
      if (!fileInput || !event.dataTransfer) return;
      fileInput.files = event.dataTransfer.files;
      describeFiles(event.dataTransfer.files);
    });
  }

  /* ------------------------------------------------------------ 提交反馈 */
  var uploadForm = document.getElementById("uploadForm");
  if (uploadForm) {
    uploadForm.addEventListener("submit", function () {
      var btn = uploadForm.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.style.opacity = ".72";
        btn.innerHTML = "正在保存…";
      }
    });
  }

  /* -------------------------------------------------------------- 提示条 */
  function dismissToast(toast) {
    toast.classList.add("is-out");
    setTimeout(function () { toast.remove(); }, 220);
  }
  Array.prototype.forEach.call(document.querySelectorAll("[data-toast]"), function (toast) {
    var close = toast.querySelector("[data-toast-close]");
    if (close) close.addEventListener("click", function () { dismissToast(toast); });
    setTimeout(function () { dismissToast(toast); }, 4200);
  });

  /* ------------------------------------------------ 图片导入：选择反馈 */
  Array.prototype.forEach.call(document.querySelectorAll(".dropzone"), function (zone) {
    var input = zone.querySelector('input[type="file"]');
    var picked = zone.querySelector(".file-picked");
    if (!input || !picked) return;
    input.addEventListener("change", function () {
      if (!input.files || !input.files.length) { picked.textContent = ""; return; }
      picked.textContent = input.files.length === 1
        ? "已选择：" + input.files[0].name
        : "已选择 " + input.files.length + " 个文件";
    });
    ["dragenter", "dragover"].forEach(function (name) {
      zone.addEventListener(name, function (event) {
        event.preventDefault();
        zone.classList.add("is-drag");
      });
    });
    ["dragleave", "drop"].forEach(function (name) {
      zone.addEventListener(name, function (event) {
        event.preventDefault();
        zone.classList.remove("is-drag");
      });
    });
  });

  var scanForm = document.getElementById("scanForm");
  if (scanForm) {
    scanForm.addEventListener("submit", function () {
      var btn = scanForm.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.style.opacity = ".72";
        btn.textContent = "正在识别，请稍候…";
      }
    });
  }
  /* ------------------------------------------------------------ 学习计时器 */
  function timerNotice(text) {
    var stack = document.getElementById("toastStack");
    if (!stack) return;
    var toast = document.createElement("div");
    toast.className = "toast toast-success";
    toast.setAttribute("data-toast", "");
    var dot = document.createElement("span");
    dot.className = "toast-dot";
    var msg = document.createElement("p");
    msg.textContent = text;
    var close = document.createElement("button");
    close.type = "button";
    close.setAttribute("aria-label", "关闭");
    close.textContent = "×";
    toast.appendChild(dot);
    toast.appendChild(msg);
    toast.appendChild(close);
    stack.appendChild(toast);
    function remove() {
      toast.classList.add("is-out");
      window.setTimeout(function () { toast.remove(); }, 220);
    }
    close.addEventListener("click", remove);
    window.setTimeout(remove, 6000);
  }

  var studyStrip = document.getElementById("studyStrip");
  var stripStart = studyStrip ? studyStrip.getAttribute("data-start") : "";
  var stripClock = document.getElementById("stripClock");
  if (studyStrip && stripStart && stripClock) {
    var startedAt = new Date(stripStart.replace(" ", "T"));
    var reminded = false;
    var pad2 = function (value) { return value < 10 ? "0" + value : "" + value; };
    var tickTimer = function () {
      var seconds = Math.max(0, Math.floor((Date.now() - startedAt.getTime()) / 1000));
      stripClock.textContent = pad2(Math.floor(seconds / 3600)) + ":"
        + pad2(Math.floor(seconds % 3600 / 60)) + ":" + pad2(seconds % 60);
      // 温和提醒：只提示一次，不中断计时
      if (!reminded && seconds >= 90 * 60) {
        reminded = true;
        timerNotice("已经学习 90 分钟了，起来活动一下再继续。");
      }
      if (seconds >= 4 * 3600) studyStrip.classList.add("is-long");
    };
    tickTimer();
    window.setInterval(tickTimer, 1000);

    studyStrip.addEventListener("submit", function (event) {
      var seconds = Math.floor((Date.now() - startedAt.getTime()) / 1000);
      if (seconds >= 4 * 3600
          && !window.confirm("这次学习已经超过 4 小时，确定按实际时长结算？")) {
        event.preventDefault();
      }
    });
  }
})();
