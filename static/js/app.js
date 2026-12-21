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
  /* 所有 .dropzone 共用一套逻辑：拖入高亮 → drop 时把文件写进表单里的 file
     input 并派发 change，提交仍走原生表单，行为与点选文件完全一致。
     注意：drop / dragover 必须 preventDefault，否则浏览器不派发 drop。 */
  function initDropzone(zone) {
    var input = zone.querySelector('input[type="file"]');
    if (!input) return;
    var picked = zone.querySelector(".file-picked");
    var depth = 0;

    var thumbList = zone.querySelector("[data-thumb-list]");
    var pasteArea = zone.querySelector("[data-paste-area]");
    var objectUrl = null;

    function clearFiles() {
      input.value = "";
      try {
        input.files = new DataTransfer().files;
      } catch (error) {
        /* 老浏览器清不掉就只清预览 */
      }
      showPicked(null);
    }

    function renderThumbs() {
      if (!thumbList) return;
      thumbList.innerHTML = "";
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
        objectUrl = null;
      }
      var file = input.files && input.files[0];
      if (!file) return;
      objectUrl = URL.createObjectURL(file);
      var item = document.createElement("span");
      item.className = "thumb-item";
      var image = document.createElement("img");
      image.src = objectUrl;
      image.alt = file.name;
      image.setAttribute("data-zoom", objectUrl);
      var button = document.createElement("button");
      button.type = "button";
      button.className = "thumb-remove";
      button.title = "移除这张图片";
      button.textContent = "×";
      button.addEventListener("click", clearFiles);
      item.appendChild(image);
      item.appendChild(button);
      thumbList.appendChild(item);
    }

    function showPicked(files) {
      renderThumbs();
      if (!picked) return;
      if (!files || !files.length) { picked.textContent = ""; return; }
      if (files.length === 1) {
        picked.textContent = "已选择：" + files[0].name;
      } else {
        picked.textContent = input.multiple
          ? "已选择 " + files.length + " 个文件，将批量创建资料"
          : "已选择 " + files.length + " 个文件，只会用到第一个";
      }
    }

    function hasFiles(event) {
      var types = event.dataTransfer && event.dataTransfer.types;
      if (!types) return false;
      for (var i = 0; i < types.length; i++) {
        if (types[i] === "Files") return true;
      }
      return false;
    }

    function highlight(on) {
      if (on) { zone.classList.add("is-drag"); } else { zone.classList.remove("is-drag"); }
    }

    zone.addEventListener("dragenter", function (event) {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth += 1;
      highlight(true);
    });

    zone.addEventListener("dragover", function (event) {
      if (!hasFiles(event)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      highlight(true);
    });

    zone.addEventListener("dragleave", function (event) {
      event.preventDefault();
      /* 在子元素之间移动也会触发 dragleave，用计数器避免高亮闪烁 */
      depth = Math.max(0, depth - 1);
      if (depth === 0) highlight(false);
    });

    zone.addEventListener("drop", function (event) {
      /* 阻止默认：否则浏览器会把文件当成「打开文件」，并把我们的接管作废 */
      event.preventDefault();
      depth = 0;
      highlight(false);
      var files = event.dataTransfer && event.dataTransfer.files;
      if (!files || !files.length) return;
      try {
        input.files = files;
      } catch (error) {
        /* 个别浏览器不允许直接赋值 FileList，用 DataTransfer 中转 */
        var transfer = new DataTransfer();
        Array.prototype.forEach.call(files, function (file) { transfer.items.add(file); });
        input.files = transfer.files;
      }
      input.dispatchEvent(new Event("change", { bubbles: true }));
      showPicked(input.files);
    });

    input.addEventListener("change", function () { showPicked(input.files); });

    /* Ctrl+V 粘贴截图：填进同一个 file input，走同一套预览与提交流程 */
    function clipboardImages(event) {
      var items = (event.clipboardData && event.clipboardData.items) || [];
      var files = [];
      for (var i = 0; i < items.length; i += 1) {
        if (items[i].kind !== "file") continue;
        var file = items[i].getAsFile();
        if (file && /^image\//.test(file.type || "")) files.push(file);
      }
      return files;
    }

    function acceptFiles(files, source) {
      if (!files || !files.length) return;
      var transfer = new DataTransfer();
      /* 单张上传的输入框只保留第一张，连续粘贴以最后一次为准 */
      var limit = input.multiple ? files.length : 1;
      for (var i = 0; i < limit; i += 1) transfer.items.add(files[i]);
      try {
        input.files = transfer.files;
      } catch (error) {
        return;
      }
      input.dispatchEvent(new Event("change", { bubbles: true }));
      showPicked(input.files);
      if (source === "paste" && picked) {
        picked.textContent = "已接收粘贴的图片：" + (input.files[0] ? input.files[0].name : "");
      }
    }

    function takePaste(event) {
      var files = clipboardImages(event);
      if (!files.length) return false;
      event.preventDefault();
      acceptFiles(files, "paste");
      return true;
    }

    if (pasteArea) {
      /* 有专门的粘贴框：只在这个框里接管，其他输入框的文本粘贴不受影响 */
      pasteArea.addEventListener("paste", function (event) { takePaste(event); });
      pasteArea.addEventListener("input", function () {
        if (pasteArea.value) pasteArea.value = "";
      });
    } else {
      document.addEventListener("paste", function (event) {
        if (event.defaultPrevented) return;
        /* 上传资料的弹窗里也有 dropzone：只由当前可见的那个接管 */
        if (!zone.isConnected || !zone.getClientRects().length) return;
        var target = event.target;
        if (target) {
          if (target.isContentEditable) return;
          if (target.tagName === "TEXTAREA") return;
          if (target.tagName === "INPUT" &&
              ["text", "search", "email", "url", "password", "number", "tel"]
                .indexOf(target.type) >= 0) return;
        }
        takePaste(event);
      });
    }
  }

  Array.prototype.forEach.call(document.querySelectorAll(".dropzone"), initDropzone);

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

  /* ------------------------------------------- 页面心跳（关闭网页后自动退出） */
  /* 每个标签页有自己的 id 并定期上报；页面关闭时用 sendBeacon 通知一次。
     服务端只要还有一个标签页在心跳就不会退出，全部关闭后按设置的秒数自动退出。 */
  (function () {
    if (!window.fetch || !window.sessionStorage) return;
    var KEY = "kaoyanTabId";
    var tabId = sessionStorage.getItem(KEY);
    if (!tabId) {
      tabId = Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
      sessionStorage.setItem(KEY, tabId);
    }
    var alive = true;

    function ping() {
      if (!alive) return;
      fetch("/api/presence/ping", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tab: tabId }),
        cache: "no-store",
        keepalive: true
      }).catch(function () {});
    }

    function leave(event) {
      // 进 bfcache 不算关闭，靠心跳超时兜底
      if (!alive || (event && event.persisted)) return;
      alive = false;
      var body = JSON.stringify({ tab: tabId });
      if (navigator.sendBeacon) {
        navigator.sendBeacon("/api/presence/leave",
          new Blob([body], { type: "application/json" }));
      } else {
        fetch("/api/presence/leave", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: body,
          keepalive: true
        }).catch(function () {});
      }
    }

    ping();
    window.setInterval(ping, 10000);
    window.addEventListener("pagehide", leave);
    window.addEventListener("beforeunload", leave);
    window.addEventListener("pageshow", function (event) {
      if (event.persisted) { alive = true; ping(); }
    });
  })();

  /* --------------------------------------------- 图片放大查看（data-zoom） */
  (function () {
    var overlay = null;

    function build() {
      overlay = document.createElement("div");
      overlay.className = "img-zoom";
      overlay.innerHTML = '<img alt="放大查看">' +
        '<button type="button" class="img-zoom-close" aria-label="关闭">×</button>';
      document.body.appendChild(overlay);
      overlay.addEventListener("click", function () { hide(); });
    }

    function show(src) {
      if (!overlay) build();
      overlay.querySelector("img").src = src;
      overlay.classList.add("is-open");
      document.body.classList.add("is-zoomed");
    }

    function hide() {
      if (!overlay) return;
      overlay.classList.remove("is-open");
      document.body.classList.remove("is-zoomed");
    }

    document.addEventListener("click", function (event) {
      var target = event.target;
      if (!target || typeof target.closest !== "function") return;
      var trigger = target.closest("[data-zoom]");
      if (!trigger) return;
      event.preventDefault();
      show(trigger.getAttribute("data-zoom"));
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") hide();
    });
  })();

  /* ------------------------------------------- 答案 / 题干附图（粘贴、拖入） */
  (function () {
    var zones = document.querySelectorAll("[data-attach]");
    if (!zones.length) return;

    Array.prototype.forEach.call(zones, function (zone) {
      var input = document.querySelector(zone.getAttribute("data-input") || "");
      var list = zone.querySelector("[data-attach-list]");
      var hint = zone.querySelector("[data-attach-hint]");
      var uploadUrl = zone.getAttribute("data-upload");
      if (!input || !list || !uploadUrl) return;

      function say(text) {
        if (!hint) return;
        hint.hidden = !text;
        hint.textContent = text || "";
      }

      function append(items) {
        (items || []).forEach(function (item) {
          var figure = document.createElement("figure");
          figure.className = "attach-item";
          if (list.classList.contains("is-panel")) figure.className = "attach-item wide";
          var image = document.createElement("img");
          image.alt = "附图";
          image.src = item.url;
          image.setAttribute("data-zoom", item.url);
          var button = document.createElement("button");
          button.type = "button";
          button.className = "attach-remove";
          button.title = "移除这张";
          button.setAttribute("data-attach-id", item.id);
          button.textContent = "×";
          figure.appendChild(image);
          figure.appendChild(button);
          list.appendChild(figure);
        });
      }

      function upload(files) {
        var images = Array.prototype.filter.call(files, function (file) {
          return file && /^image\//.test(file.type || "");
        });
        if (!images.length) return;
        var form = new FormData();
        images.forEach(function (file) {
          form.append("image", file, file.name || "pasted.png");
        });
        var cardId = zone.getAttribute("data-card");
        var draftId = zone.getAttribute("data-draft");
        var token = zone.getAttribute("data-token");
        if (cardId) form.append("card_id", cardId);
        if (draftId) form.append("draft_id", draftId);
        if (token) form.append("token", token);
        var slot = zone.getAttribute("data-slot");
        if (slot) form.append("slot", slot);
        say("正在保存图片…");
        fetch(uploadUrl, { method: "POST", body: form, credentials: "same-origin" })
          .then(function (response) { return response.json(); })
          .then(function (data) {
            if (!data.ok) { say(data.error || "图片没能保存"); return; }
            append(data.items);
            say("");
          })
          .catch(function () { say("图片没能保存，请再试一次"); });
      }

      input.addEventListener("paste", function (event) {
        var clipboard = event.clipboardData;
        if (!clipboard || !clipboard.items) return;
        var files = [];
        Array.prototype.forEach.call(clipboard.items, function (item) {
          if (item.kind !== "file") return;
          var file = item.getAsFile();
          if (file) files.push(file);
        });
        if (!files.length) return;
        event.preventDefault();
        upload(files);
      });

      // 拖入：文本框和附图区本身都接收，落到哪个区就进哪个区
      function bindDrop(target) {
        ["dragenter", "dragover"].forEach(function (name) {
          target.addEventListener(name, function (event) {
            if (event.dataTransfer && event.dataTransfer.types.indexOf("Files") < 0) return;
            event.preventDefault();
            zone.classList.add("is-dragging");
          });
        });
        ["dragleave", "dragend", "drop"].forEach(function (name) {
          target.addEventListener(name, function () { zone.classList.remove("is-dragging"); });
        });
        target.addEventListener("drop", function (event) {
          var files = event.dataTransfer && event.dataTransfer.files;
          if (!files || !files.length) return;
          event.preventDefault();
          event.stopPropagation();
          upload(files);
        });
      }

      bindDrop(input);
      bindDrop(zone);

      list.addEventListener("click", function (event) {
        var target = event.target;
        if (!target || typeof target.closest !== "function") return;
        var button = target.closest("[data-attach-id]");
        if (!button) return;
        event.preventDefault();
        fetch("/review/attachments/" + button.getAttribute("data-attach-id") + "/delete",
              { method: "POST", credentials: "same-origin" })
          .then(function (response) { return response.json(); })
          .then(function (data) {
            if (!data.ok) { say("移除失败，请重试"); return; }
            var figure = button.closest(".attach-item");
            if (figure) figure.remove();
          })
          .catch(function () { say("移除失败，请重试"); });
      });
    });
  })();
})();
