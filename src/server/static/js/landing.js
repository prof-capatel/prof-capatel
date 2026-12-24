/* Curiosity HUB Public Website Interactive Controllers */
(function () {
  'use strict';

  // -----------------------------------------------------------------------
  // 1. Navigation Dropdowns & Mobile Drawer
  // -----------------------------------------------------------------------
  window.toggleDropdown = function (id, event) {
    if (event) { event.preventDefault(); event.stopPropagation(); }
    document.querySelectorAll('.nav-dropdown').forEach(function (el) {
      if (el.id !== id) {
        el.classList.remove('open');
        var btn = el.querySelector('button[aria-expanded]');
        if (btn) btn.setAttribute('aria-expanded', 'false');
      }
    });
    var target = document.getElementById(id);
    if (!target) return;
    var isOpen = target.classList.toggle('open');
    var trigger = target.querySelector('button[aria-expanded]');
    if (trigger) trigger.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
  };

  window.toggleMobileDrawer = function () {
    var drawer = document.getElementById('mobileDrawer');
    var btn = document.getElementById('mobileMenuBtn');
    if (!drawer || !btn) return;
    var open = drawer.classList.toggle('open');
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  };

  document.addEventListener('click', function (e) {
    document.querySelectorAll('.nav-dropdown.open').forEach(function (el) {
      if (!el.contains(e.target)) {
        el.classList.remove('open');
        var btn = el.querySelector('button[aria-expanded]');
        if (btn) btn.setAttribute('aria-expanded', 'false');
      }
    });
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      document.querySelectorAll('.nav-dropdown.open').forEach(function (el) {
        el.classList.remove('open');
        var btn = el.querySelector('button[aria-expanded]');
        if (btn) btn.setAttribute('aria-expanded', 'false');
      });
      if (window.closeFreeDemoModal) window.closeFreeDemoModal();
    }
  });

  // -----------------------------------------------------------------------
  // 2. Accessible Tabs (Product Showcase & Help Role Tabs)
  // -----------------------------------------------------------------------
  window.switchTabGroup = function (groupName, tabId) {
    var buttons = document.querySelectorAll('[data-tab-group="' + groupName + '"]');
    var panels = document.querySelectorAll('[data-tab-panel="' + groupName + '"]');
    buttons.forEach(function (btn) {
      var active = btn.getAttribute('data-tab-id') === tabId;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    panels.forEach(function (panel) {
      var match = panel.getAttribute('data-tab-id') === tabId;
      if (match) {
        panel.removeAttribute('hidden');
      } else {
        panel.setAttribute('hidden', 'hidden');
      }
    });
  };

  // Backwards-compatible alias
  window.selectProductView = function (key) {
    window.switchTabGroup('products', key);
  };

  // -----------------------------------------------------------------------
  // 3. FAQ Accordion
  // -----------------------------------------------------------------------
  window.toggleFaqItem = function (btn) {
    var item = btn.closest('.faq-item');
    if (!item) return;
    var isOpen = item.classList.toggle('open');
    btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
  };

  // -----------------------------------------------------------------------
  // 4. Homepage Embedded ROI Calculator (Formula Estimate Only)
  // -----------------------------------------------------------------------
  window.updateHomeRoi = function () {
    var staffEl = document.getElementById('roiStaffCount');
    var minsEl = document.getElementById('roiLeakMins');
    var hwEl = document.getElementById('roiHwCount');
    var outHw = document.getElementById('roiOutHardware');
    var outMo = document.getElementById('roiOutMonthly');
    if (!staffEl || !minsEl || !hwEl || !outHw || !outMo) return;

    var staff = Math.max(1, parseInt(staffEl.value, 10) || 25);
    var mins = Math.max(0, parseInt(minsEl.value, 10) || 0);
    var branches = Math.max(1, parseInt(hwEl.value, 10) || 1);

    // Clear transparent formula based on user inputs (15,000 INR assumed per device placeholder)
    var hwSaved = branches * 15000;
    var monthlyHoursSaved = Math.round((staff * mins * 26) / 60);

    outHw.textContent = '₹' + hwSaved.toLocaleString('en-IN');
    outMo.textContent = monthlyHoursSaved.toLocaleString('en-IN') + ' hrs/mo';
  };

  window.openPricingInquiry = function (editionName) {
    var sel = document.getElementById('inqEdition');
    if (sel && editionName) {
      for (var i = 0; i < sel.options.length; i++) {
        if (sel.options[i].value.toLowerCase() === editionName.toLowerCase()) {
          sel.selectedIndex = i;
          break;
        }
      }
    }
    var formEl = document.getElementById('inquiryForm');
    var contactEl = (formEl && formEl.closest('.card')) || document.getElementById('contact');
    if (contactEl && typeof contactEl.scrollIntoView === 'function') {
      contactEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
    setTimeout(function () {
      var nameEl = document.getElementById('inqName');
      if (nameEl) nameEl.focus();
    }, 350);
  };

  // -----------------------------------------------------------------------
  // 5. Contact Form (Backend POST /api/v1/contact + Direct WhatsApp Option)
  // -----------------------------------------------------------------------
  window.handleInquirySubmit = async function (event) {
    event.preventDefault();
    var fb = document.getElementById('formFeedback');
    var btn = document.getElementById('btnSubmitInquiry');
    var name = (document.getElementById('inqName') || {}).value || '';
    var company = (document.getElementById('inqCompany') || {}).value || '';
    var email = (document.getElementById('inqEmail') || {}).value || '';
    var phone = (document.getElementById('inqPhone') || {}).value || '';
    var edition = (document.getElementById('inqEdition') || {}).value || 'Pro';
    var msg = (document.getElementById('inqMessage') || {}).value || '';
    var website = (document.getElementById('inqWebsite') || {}).value || '';

    if (name.trim().length < 2 || company.trim().length < 2 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) || phone.replace(/[^0-9]/g, '').length < 7) {
      if (fb) {
        fb.hidden = false;
        fb.className = 'alert alert-error';
        fb.textContent = 'Please fill in your name, company name, valid work email, and mobile number.';
      }
      return;
    }

    var origText = btn ? btn.textContent : 'Submit Inquiry';
    if (btn) { btn.disabled = true; btn.textContent = 'Sending inquiry...'; }
    if (fb) fb.hidden = true;

    try {
      var res = await fetch('/api/v1/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: name.trim(),
          company_name: company.trim(),
          email: email.trim().toLowerCase(),
          phone: phone.trim(),
          edition: edition,
          message: msg.trim(),
          website: website
        })
      });
      var data = await res.json();
      if (res.ok) {
        var waHref = data.whatsapp_url || 'https://wa.me/918866868245';
        if (fb) {
          fb.hidden = false;
          fb.className = 'alert alert-success';
          fb.innerHTML =
            '<strong>' + escapeHtml(data.message || 'Thank you! Your inquiry has been received.') + '</strong><br>' +
            'Need an immediate reply? <a class="btn btn-whatsapp btn-sm" style="margin-top:8px;" href="' + waHref + '" target="_blank" rel="noopener noreferrer">Chat on WhatsApp</a>';
        }
        var form = document.getElementById('inquiryForm');
        if (form) form.reset();
      } else {
        if (fb) {
          fb.hidden = false;
          fb.className = 'alert alert-error';
          fb.textContent = data.detail || 'Unable to submit inquiry. Please try again.';
        }
      }
    } catch (e) {
      if (fb) {
        fb.hidden = false;
        fb.className = 'alert alert-error';
        fb.textContent = 'Network error. Please message us on WhatsApp at +91 8866868245.';
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = origText; }
    }
  };

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  // -----------------------------------------------------------------------
  // 6. Trial / Demo Controller (Shared across /free-trial page & Demo Modal)
  //    Preserves exact field names & /api/v1/demo/* endpoints.
  // -----------------------------------------------------------------------
  var trialResendTimer = null;

  function showError(id, msg) {
    var el = document.getElementById(id);
    if (el) { el.textContent = msg; el.hidden = false; }
  }
  function clearErrors(form) {
    if (!form) return;
    form.querySelectorAll('.field-error').forEach(function (el) { el.textContent = ''; el.hidden = true; });
    form.querySelectorAll('[aria-invalid]').forEach(function (el) { el.removeAttribute('aria-invalid'); });
  }
  function markInvalid(inputId, errId, msg) {
    var inp = document.getElementById(inputId);
    if (inp) inp.setAttribute('aria-invalid', 'true');
    showError(errId, msg);
  }

  window.openFreeDemoModal = function () {
    var modal = document.getElementById('freeDemoModal');
    if (!modal) { window.location.href = '/free-trial'; return; }
    modal.classList.add('open');
    window.goToDemoStep1();
    var inp = document.getElementById('demoName');
    if (inp) inp.focus();
  };

  window.closeFreeDemoModal = function () {
    var modal = document.getElementById('freeDemoModal');
    if (modal) modal.classList.remove('open');
    if (trialResendTimer) clearInterval(trialResendTimer);
  };

  window.goToDemoStep1 = function () {
    var s1 = document.getElementById('demoStep1');
    var s2 = document.getElementById('demoStep2');
    var s3 = document.getElementById('demoStep3');
    if (s1) s1.hidden = false;
    if (s2) s2.hidden = true;
    if (s3) s3.hidden = true;
    updateStepPills(1);
    var fb = document.getElementById('demoStep1Feedback');
    if (fb) fb.hidden = true;
    if (trialResendTimer) clearInterval(trialResendTimer);
    var emailInp = document.getElementById('demoEmail');
    if (emailInp) emailInp.focus();
  };

  function updateStepPills(activeStep) {
    document.querySelectorAll('[data-trial-step]').forEach(function (el) {
      var n = parseInt(el.getAttribute('data-trial-step'), 10);
      el.classList.toggle('is-active', n === activeStep);
      el.classList.toggle('is-done', n < activeStep);
    });
  }

  function startTrialTimer(sec) {
    if (trialResendTimer) clearInterval(trialResendTimer);
    var rem = sec;
    var span = document.getElementById('resendTimer');
    var txt = document.getElementById('resendCountdownText');
    var btn = document.getElementById('btnResendOtp');
    if (txt) txt.hidden = false;
    if (btn) { btn.hidden = true; btn.disabled = false; }
    if (span) span.textContent = String(rem);

    trialResendTimer = setInterval(function () {
      rem--;
      if (rem <= 0) {
        clearInterval(trialResendTimer);
        if (txt) txt.hidden = true;
        if (btn) btn.hidden = false;
      } else if (span) {
        span.textContent = String(rem);
      }
    }, 1000);
  }

  function validateStep1() {
    var form = document.getElementById('demoRequestForm');
    clearErrors(form);
    var name = (document.getElementById('demoName') || {}).value || '';
    var company = (document.getElementById('demoCompany') || {}).value || '';
    var mobile = (document.getElementById('demoMobile') || {}).value || '';
    var email = (document.getElementById('demoEmail') || {}).value || '';
    var website = (document.getElementById('demoWebsite') || {}).value || '';
    var ok = true;

    if (name.trim().length < 2) {
      markInvalid('demoName', 'errDemoName', 'Enter your full name (at least 2 characters).');
      ok = false;
    }
    if (company.trim().length < 2) {
      markInvalid('demoCompany', 'errDemoCompany', 'Enter your company or business name.');
      ok = false;
    }
    var digits = mobile.replace(/[^0-9]/g, '');
    if (digits.length < 7 || digits.length > 15) {
      markInvalid('demoMobile', 'errDemoMobile', 'Enter a valid mobile number (10 digits recommended).');
      ok = false;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      markInvalid('demoEmail', 'errDemoEmail', 'Enter a valid work email address.');
      ok = false;
    }
    return ok ? {
      name: name.trim(),
      company_name: company.trim(),
      mobile: mobile.trim(),
      email: email.trim().toLowerCase(),
      website: website
    } : null;
  }

  window.handleDemoRequestOtp = async function (event) {
    event.preventDefault();
    var payload = validateStep1();
    var fb = document.getElementById('demoStep1Feedback');
    if (!payload) {
      if (fb) { fb.hidden = false; fb.className = 'alert alert-error'; fb.textContent = 'Please fix the highlighted fields above.'; }
      return;
    }

    var btn = document.getElementById('btnRequestOtp');
    if (fb) fb.hidden = true;
    if (btn) { btn.disabled = true; btn.textContent = 'Sending verification code...'; }

    try {
      var res = await fetch('/api/v1/demo/request-otp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      var data = await res.json();
      if (res.ok) {
        var disp = document.getElementById('displayTargetEmail');
        if (disp) disp.textContent = payload.email;
        document.getElementById('demoStep1').hidden = true;
        document.getElementById('demoStep2').hidden = false;
        updateStepPills(2);
        var s2fb = document.getElementById('demoStep2Feedback');
        if (s2fb) s2fb.hidden = true;
        var otpInp = document.getElementById('demoOtpCode');
        if (otpInp) { otpInp.value = ''; otpInp.focus(); }
        startTrialTimer(60);
      } else {
        if (fb) {
          fb.hidden = false; fb.className = 'alert alert-error';
          fb.textContent = data.detail || 'Unable to send verification code. Please check details.';
        }
      }
    } catch (e) {
      if (fb) {
        fb.hidden = false; fb.className = 'alert alert-error';
        fb.textContent = 'Network error reaching the server. Please try again.';
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'Send Verification Code'; }
    }
  };

  window.handleResendOtp = async function () {
    var payload = validateStep1();
    var fb = document.getElementById('demoStep2Feedback');
    var btn = document.getElementById('btnResendOtp');
    if (!payload) { window.goToDemoStep1(); return; }
    if (btn) { btn.disabled = true; btn.textContent = 'Sending...'; }

    try {
      var res = await fetch('/api/v1/demo/request-otp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      var data = await res.json();
      if (res.ok) {
        if (fb) { fb.hidden = false; fb.className = 'alert alert-success'; fb.textContent = 'A new 6-digit code was sent to ' + payload.email + '.'; }
        startTrialTimer(60);
      } else {
        if (fb) { fb.hidden = false; fb.className = 'alert alert-error'; fb.textContent = data.detail || 'Unable to resend code right now.'; }
        if (btn) { btn.disabled = false; btn.textContent = 'Resend code'; }
      }
    } catch (e) {
      if (fb) { fb.hidden = false; fb.className = 'alert alert-error'; fb.textContent = 'Network error. Please try again.'; }
      if (btn) { btn.disabled = false; btn.textContent = 'Resend code'; }
    }
  };

  window.handleDemoVerifyOtp = async function (event) {
    event.preventDefault();
    var form = document.getElementById('demoVerifyForm');
    clearErrors(form);
    var email = ((document.getElementById('demoEmail') || {}).value || '').trim().toLowerCase();
    var otp = ((document.getElementById('demoOtpCode') || {}).value || '').trim();
    var fb = document.getElementById('demoStep2Feedback');

    if (!/^[0-9]{6}$/.test(otp)) {
      markInvalid('demoOtpCode', 'errDemoOtp', 'Enter the 6-digit numeric code sent to your email.');
      return;
    }

    var btn = document.getElementById('btnVerifyOtp');
    if (fb) fb.hidden = true;
    if (btn) { btn.disabled = true; btn.textContent = 'Creating your 7-day workspace...'; }

    try {
      var res = await fetch('/api/v1/demo/verify-and-provision', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email, otp: otp })
      });
      var data = await res.json();
      if (res.ok) {
        var s3 = document.getElementById('demoStep3');
        if (s3) {
          document.getElementById('demoStep2').hidden = true;
          s3.hidden = false;
          updateStepPills(3);
          var uEl = document.getElementById('trialCredUser');
          var pEl = document.getElementById('trialCredPass');
          var lEl = document.getElementById('trialLoginLink');
          var dEl = document.getElementById('trialDashLink');
          var eEl = document.getElementById('trialExpText');
          if (uEl && data.credentials) uEl.textContent = data.credentials.username;
          if (pEl && data.credentials) pEl.textContent = data.credentials.password;
          if (eEl && data.tenant) eEl.textContent = data.tenant.expires_at;
          if (lEl) lEl.href = data.login_url || '/saas';
          if (dEl) dEl.href = data.redirect_url || '/dashboard';
        } else {
          if (fb) {
            fb.hidden = false; fb.className = 'alert alert-success';
            fb.innerHTML = '<strong>Trial Ready!</strong> Credentials sent to ' + escapeHtml(email) + '. Redirecting to dashboard...';
          }
          setTimeout(function () { window.location.href = data.redirect_url || '/dashboard'; }, 1500);
        }
      } else {
        if (fb) { fb.hidden = false; fb.className = 'alert alert-error'; fb.textContent = data.detail || 'Invalid verification code.'; }
        if (btn) { btn.disabled = false; btn.textContent = 'Verify & Launch Trial'; }
      }
    } catch (e) {
      if (fb) { fb.hidden = false; fb.className = 'alert alert-error'; fb.textContent = 'Network error. Please try again.'; }
      if (btn) { btn.disabled = false; btn.textContent = 'Verify & Launch Trial'; }
    }
  };

  // -----------------------------------------------------------------------
  // 7. Help Page Live Search Filter
  // -----------------------------------------------------------------------
  window.filterHelpManual = function (query) {
    var q = (query || '').trim().toLowerCase();
    var cards = document.querySelectorAll('.help-step-card');
    var countEl = document.getElementById('helpSearchCount');
    var shown = 0;
    cards.forEach(function (card) {
      var hay = (card.textContent || '').toLowerCase();
      var match = !q || hay.indexOf(q) !== -1;
      card.style.display = match ? '' : 'none';
      if (match) shown++;
    });
    if (countEl) {
      countEl.textContent = q ? (shown + ' matching topic(s) found') : '';
    }
  };

  document.addEventListener('DOMContentLoaded', function () {
    if (document.getElementById('roiStaffCount')) window.updateHomeRoi();
    try {
      var params = new URLSearchParams(window.location.search || '');
      var preEdition = params.get('edition');
      if (preEdition) {
        var sel = document.getElementById('inqEdition');
        if (sel) {
          for (var i = 0; i < sel.options.length; i++) {
            if (sel.options[i].value.toLowerCase() === preEdition.toLowerCase()) {
              sel.selectedIndex = i;
              break;
            }
          }
        }
      }
    } catch (e) {}
  });
})();
