/**
 * form-validation.js — friendly browser-side checks for forms with [data-validate].
 * Uses the HTML5 rules Django already puts on widgets (required, maxlength, min, max,
 * type=email ...). This is only for speed and comfort: the server validates everything again.
 */
(function () {
  "use strict";

  function messageFor(field) {
    var v = field.validity;
    var label = (field.labels && field.labels[0] ? field.labels[0].textContent : field.name || "This field").replace("*", "").trim();
    if (v.valueMissing) return label + " is required.";
    if (v.typeMismatch && field.type === "email") return "Enter a valid email address.";
    if (v.typeMismatch) return "Enter a valid value.";
    if (v.tooShort) return label + " must be at least " + field.minLength + " characters.";
    if (v.tooLong) return label + " must be at most " + field.maxLength + " characters.";
    if (v.rangeUnderflow) return label + " must be at least " + field.min + ".";
    if (v.rangeOverflow) return label + " must be at most " + field.max + ".";
    if (v.stepMismatch) return "Enter a valid number.";
    if (v.patternMismatch) return field.title || "Enter a value in the correct format.";
    if (v.badInput) return "Enter a valid value.";
    return field.validationMessage;
  }

  function clearError(field) {
    field.classList.remove("is-invalid");
    field.removeAttribute("aria-invalid");
    var next = field.parentElement.querySelector(".field-error[data-client-error]");
    if (next) next.remove();
  }

  function showError(field, text) {
    clearError(field);
    field.classList.add("is-invalid");
    field.setAttribute("aria-invalid", "true");
    var p = document.createElement("p");
    p.className = "field-error";
    p.setAttribute("data-client-error", "");
    p.textContent = text;
    field.insertAdjacentElement("afterend", p);
  }

  function checkField(field) {
    if (field.type === "hidden" || field.disabled) return true;
    // Password confirmation: fields named password2 / new_password2 must match password1.
    if (/password2$/.test(field.name)) {
      var first = field.form.querySelector('[name="' + field.name.replace(/2$/, "1") + '"]');
      field.setCustomValidity(first && first.value !== field.value ? "The two passwords don't match." : "");
    }
    if (field.checkValidity()) { clearError(field); return true; }
    showError(field, messageFor(field));
    return false;
  }

  document.querySelectorAll("form[data-validate]").forEach(function (form) {
    var fields = form.querySelectorAll("input, select, textarea");
    fields.forEach(function (field) {
      field.addEventListener("blur", function () { checkField(field); });
      field.addEventListener("input", function () { if (field.classList.contains("is-invalid")) checkField(field); });
    });
    form.addEventListener("submit", function (e) {
      var firstBad = null;
      fields.forEach(function (f) { if (!checkField(f) && !firstBad) firstBad = f; });
      if (firstBad) {
        e.preventDefault();
        e.stopImmediatePropagation();
        firstBad.focus();
        if (window.showToast) window.showToast("Please fix the highlighted fields.", "error");
      }
    });
  });

  // Highlight fields that came back with server-side errors.
  document.querySelectorAll(".field-error[data-server-error]").forEach(function (err) {
    var field = err.parentElement.querySelector("input, select, textarea");
    if (field) { field.classList.add("is-invalid"); field.setAttribute("aria-invalid", "true"); }
  });
})();
