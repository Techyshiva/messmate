/**
 * MessMate — app.js
 * Vanilla JS for AJAX interactions, toast notifications, sidebar toggle
 */

'use strict';

/* =========================================================
   CSRF Token Helper
   ========================================================= */

/**
 * Get the CSRF token from the cookie (required for Django POST requests).
 */
function getCSRFToken() {
  const name = 'csrftoken';
  const cookies = document.cookie.split(';');
  for (let cookie of cookies) {
    const [k, v] = cookie.trim().split('=');
    if (k === name) return decodeURIComponent(v);
  }
  return '';
}

/* =========================================================
   Toast Notifications
   ========================================================= */

/**
 * Show a toast notification.
 * @param {string} message  - Text to display.
 * @param {string} type     - 'success' | 'error' | 'warning'
 * @param {number} duration - Milliseconds before auto-dismiss (default 4000).
 */
function showToast(message, type = 'success', duration = 4000) {
  const container = document.getElementById('mm-toast-container');
  if (!container) return;

  const icons = {
    success: '✅',
    error:   '❌',
    warning: '⚠️',
  };

  const toast = document.createElement('div');
  toast.className = `mm-toast toast-${type}`;
  toast.innerHTML = `
    <span class="toast-icon">${icons[type] || 'ℹ️'}</span>
    <span class="toast-msg">${message}</span>
  `;

  container.appendChild(toast);

  // Auto-dismiss
  setTimeout(() => {
    toast.style.animation = 'toastOut 0.3s ease forwards';
    setTimeout(() => toast.remove(), 320);
  }, duration);
}

/* =========================================================
   Sidebar Toggle (Mobile)
   ========================================================= */

function initSidebar() {
  const toggleBtn = document.getElementById('sidebar-toggle');
  const sidebar   = document.getElementById('mm-sidebar');
  const overlay   = document.getElementById('mm-overlay');

  if (!toggleBtn || !sidebar) return;

  function openSidebar() {
    sidebar.classList.add('show');
    overlay && overlay.classList.add('show');
    document.body.style.overflow = 'hidden';
  }

  function closeSidebar() {
    sidebar.classList.remove('show');
    overlay && overlay.classList.remove('show');
    document.body.style.overflow = '';
  }

  toggleBtn.addEventListener('click', openSidebar);
  overlay && overlay.addEventListener('click', closeSidebar);

  // Close on nav link click (mobile UX)
  sidebar.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', () => {
      if (window.innerWidth < 992) closeSidebar();
    });
  });
}

/* =========================================================
   Quick-Action: Unified Leave Toggle (AJAX)
   ========================================================= */

/**
 * Single toggle button handler for leave status.
 *
 * Reads `data-on-leave` attribute on the button to decide direction:
 *   "false" → student is present  → clicking marks them as Left Today
 *   "true"  → student is on leave → clicking marks them as Returned Today
 *
 * After success, the button morphs visually (highlighted amber when on leave,
 * subtle default when present) with a smooth CSS transition.
 *
 * @param {number}      studentId - Student PK
 * @param {HTMLElement} btn       - The toggle button element
 */
async function toggleLeave(studentId, btn) {
  const isOnLeave = btn.dataset.onLeave === 'true';

  // Confirmation dialog — context-aware message
  const confirmMsg = isOnLeave
    ? '✈️ Mark this student as Returned Today?'
    : '🛫 Mark this student as Left Today?';

  if (!confirm(confirmMsg)) return;

  // Show spinner while request is in flight
  const originalHtml = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1" role="status"></span>`;

  try {
    const endpoint = isOnLeave
      ? `/api/returned-today/${studentId}/`
      : `/api/left-today/${studentId}/`;

    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'X-CSRFToken': getCSRFToken(),
        'Content-Type': 'application/json',
      },
    });

    const data = await resp.json();

    if (data.success) {
      // Flip the state
      const nowOnLeave = !isOnLeave;
      btn.dataset.onLeave = String(nowOnLeave);

      // Update button visuals
      applyLeaveButtonState(btn, nowOnLeave);

      // Update the "On Leave" pill badge (mobile + desktop)
      const badge = document.getElementById(`leave-badge-${studentId}`);
      if (badge) {
        badge.style.display = nowOnLeave ? 'inline-flex' : 'none';
      }

      // Toast message — add credit hint when returning from long leave
      let msg = data.message;
      if (!isOnLeave === false && data.qualifies) {
        msg += ' 🎉 Leave credit will apply in next bill!';
      }
      showToast(msg, 'success');

    } else {
      // Restore original HTML on failure
      btn.innerHTML = originalHtml;
      showToast(data.message, 'error');
    }
  } catch (err) {
    btn.innerHTML = originalHtml;
    showToast('Network error. Please try again.', 'error');
    console.error('toggleLeave error:', err);
  } finally {
    btn.disabled = false;
  }
}

/**
 * Apply the correct visual style to a leave toggle button based on state.
 *
 * ON LEAVE state  → amber filled, glowing, "On Leave ✈" label
 * PRESENT state   → subtle outline, "Mark Leave" label
 *
 * @param {HTMLElement} btn       - The button element
 * @param {boolean}     isOnLeave - Current leave state after the action
 */
function applyLeaveButtonState(btn, isOnLeave) {
  if (isOnLeave) {
    // Active / highlighted state — student is on leave
    btn.className = btn.className.replace(/btn-leave-toggle\S*/g, '').trim();
    btn.classList.add('btn-leave-toggle', 'btn-leave-active');
    btn.title = 'Student is on leave — click to mark as Returned';
    btn.innerHTML = `<i class="fas fa-plane-departure me-1"></i><span class="leave-btn-label">On Leave</span>`;
  } else {
    // Idle state — student is present
    btn.className = btn.className.replace(/btn-leave-toggle\S*/g, '').trim();
    btn.classList.add('btn-leave-toggle');
    btn.title = 'Click to mark as Left Today';
    btn.innerHTML = `<i class="fas fa-plane me-1"></i><span class="leave-btn-label">Mark Leave</span>`;
  }
}

/* =========================================================
   UI State Updates
   ========================================================= */

/**
 * Toggle button loading state with spinner.
 */
function setButtonLoading(btn, isLoading) {
  if (!btn) return;
  btn.disabled = isLoading;
  if (isLoading) {
    btn.dataset.originalHtml = btn.innerHTML;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm" role="status"></span>`;
  } else {
    btn.innerHTML = btn.dataset.originalHtml || btn.innerHTML;
  }
}

/* =========================================================
   Django Messages → Toasts
   ========================================================= */

/**
 * Convert Django messages (rendered as hidden data attributes) to toasts.
 * Called on page load to show any server-side flash messages as toasts.
 */
function initDjangoMessages() {
  const msgs = document.querySelectorAll('[data-django-message]');
  msgs.forEach(el => {
    const text  = el.dataset.djangoMessage;
    const level = el.dataset.djangoLevel || 'success';
    const typeMap = { success: 'success', error: 'error', warning: 'warning', info: 'success' };
    showToast(text, typeMap[level] || 'success', 5000);
  });
}

/* =========================================================
   Live Clock — Dashboard System Time
   =========================================================
   Updates the #liveClock element every second with the client's
   local date and time. Formatted clearly so the admin knows
   exactly what date will be stamped on leave/return actions.
   ========================================================= */

/**
 * Initialise the live system clock on the dashboard.
 * Targets the element with id="liveClock" — if absent (other pages)
 * the function exits immediately so it is safe to call globally.
 */
function initLiveClock() {
  const clockEl = document.getElementById('liveClock');
  if (!clockEl) return;

  /** Format a Date into "Friday, 29 May 2026 — 03:08:42 AM" */
  function formatDateTime(date) {
    const dayName = date.toLocaleDateString('en-IN', { weekday: 'long' });
    const day     = String(date.getDate()).padStart(2, '0');
    const month   = date.toLocaleDateString('en-IN', { month: 'long' });
    const year    = date.getFullYear();

    // 12-hour time with seconds
    let hours   = date.getHours();
    const mins  = String(date.getMinutes()).padStart(2, '0');
    const secs  = String(date.getSeconds()).padStart(2, '0');
    const ampm  = hours >= 12 ? 'PM' : 'AM';
    hours = hours % 12 || 12;
    const hh = String(hours).padStart(2, '0');

    return `${dayName}, ${day} ${month} ${year} — ${hh}:${mins}:${secs} ${ampm}`;
  }

  function tick() {
    clockEl.textContent = formatDateTime(new Date());
  }

  tick();                          // Paint immediately on load (no 1s blank)
  setInterval(tick, 1000);         // Refresh every second
}

/* =========================================================
   Invoice Print
   ========================================================= */

function printInvoice() {
  window.print();
}

/* =========================================================
   Init
   ========================================================= */

document.addEventListener('DOMContentLoaded', () => {
  initSidebar();
  initDjangoMessages();
  initLiveClock();
});
