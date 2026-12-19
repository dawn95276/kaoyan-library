/* 知识点确认页：科目 → 章节 → 小节联动，以及新增 / 删除条目 */
(function () {
  "use strict";

  var dataEl = document.getElementById("chapterData");
  var list = document.getElementById("pointsList");
  var form = document.getElementById("pointsForm");
  if (!dataEl || !list || !form) return;

  var chapters = [];
  try { chapters = JSON.parse(dataEl.textContent || "[]"); } catch (e) { chapters = []; }

  function chaptersOf(subjectId) {
    return chapters.filter(function (item) {
      return !item.parent_id && String(item.subject_id) === String(subjectId);
    });
  }

  function sectionsOf(chapterId) {
    return chapters.filter(function (item) {
      return String(item.parent_id) === String(chapterId);
    });
  }

  function fill(select, items, selected, placeholder) {
    var html = '<option value="">' + placeholder + "</option>";
    items.forEach(function (item) {
      html += '<option value="' + item.id + '"' +
        (String(selected) === String(item.id) ? " selected" : "") + ">" +
        item.name.replace(/</g, "&lt;") + "</option>";
    });
    select.innerHTML = html;
  }

  function setupRow(row) {
    if (row.dataset.ready === "1") return;
    row.dataset.ready = "1";

    var subject = row.querySelector(".subject-select");
    var chapter = row.querySelector(".chapter-select");
    var section = row.querySelector(".section-select");
    var keepChapter = row.dataset.chapter || "";
    var keepSection = row.dataset.section || "";

    function refreshChapters(selected) {
      fill(chapter, chaptersOf(subject.value), selected || "", "选择章节");
      if (!subject.value) {
        fill(chapter, [], "", "先选科目");
      }
    }

    function refreshSections(selected) {
      fill(section, sectionsOf(chapter.value), selected || "", "选择小节（可空）");
      if (!chapter.value) fill(section, [], "", "先选章节");
    }

    if (subject.value) {
      refreshChapters(keepChapter);
      if (keepChapter) refreshSections(keepSection);
    } else {
      fill(chapter, [], "", "先选科目");
      fill(section, [], "", "先选章节");
    }

    subject.addEventListener("change", function () {
      refreshChapters("");
      refreshSections("");
    });
    chapter.addEventListener("change", function () { refreshSections(""); });

    var remove = row.querySelector(".remove-point");
    if (remove) {
      remove.addEventListener("click", function () {
        if (list.querySelectorAll(".point-row").length > 1) {
          row.remove();
        } else {
          row.querySelectorAll("input, textarea").forEach(function (el) { el.value = ""; });
          subject.value = "";
          refreshChapters("");
          refreshSections("");
        }
        renumber();
      });
    }
  }

  function renumber() {
    var rows = list.querySelectorAll(".point-row");
    rows.forEach(function (row, index) {
      var badge = row.querySelector(".point-index");
      if (badge) badge.textContent = index + 1;
    });
    var counter = document.getElementById("pointCount");
    if (counter) counter.textContent = rows.length;
  }

  list.querySelectorAll(".point-row").forEach(setupRow);

  var addBtn = document.getElementById("addPoint");
  var template = document.getElementById("pointRowTemplate");
  if (addBtn && template) {
    addBtn.addEventListener("click", function () {
      var fragment = template.content.cloneNode(true);
      var row = fragment.querySelector(".point-row");
      list.appendChild(fragment);
      setupRow(row);
      renumber();
      var input = row.querySelector('input[name="title"]');
      if (input) { input.focus(); row.scrollIntoView({ block: "center", behavior: "smooth" }); }
    });
  }

  // 提交前简单校验：至少一条标题 + 科目
  form.addEventListener("submit", function (event) {
    var rows = list.querySelectorAll(".point-row");
    var valid = 0;
    rows.forEach(function (row) {
      var title = row.querySelector('input[name="title"]').value.trim();
      var subject = row.querySelector(".subject-select").value;
      if (title && subject) valid += 1;
    });
    if (!valid) {
      event.preventDefault();
      window.alert("请至少保留一条填写了标题并选择了科目的知识点。");
    }
  });
})();
