(function () {
  "use strict";

  function setModalOpen(modalId, open) {
    var modal = document.getElementById(modalId);
    if (!modal) return null;
    if (open) {
      modal.classList.add("active");
      modal.style.display = "flex";
    } else {
      modal.classList.remove("active");
      modal.style.display = "none";
    }
    return modal;
  }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg, isError) {
    if (typeof window.showToast === "function" && window.showToast !== showToast) {
      window.showToast(msg, isError ? "error" : "success");
      return;
    }
    var box = document.getElementById("taskPageAlert");
    if (!box) return;
    box.style.display = "block";
    box.className = "alert " + (isError ? "alert-danger" : "alert-success");
    box.style.padding = "10px 14px";
    box.style.borderRadius = "8px";
    box.style.marginBottom = "14px";
    box.style.background = isError ? "rgba(220,38,38,0.12)" : "rgba(16,185,129,0.12)";
    box.style.color = isError ? "#b91c1c" : "#047857";
    box.style.border = "1px solid " + (isError ? "#fca5a5" : "#6ee7b7");
    box.textContent = msg;
    setTimeout(function () {
      box.style.display = "none";
    }, 5000);
  }

  function priorityBadge(priority) {
    var map = {
      Urgent: "background:rgba(220,38,38,0.14);color:#b91c1c;border:1px solid rgba(220,38,38,0.35);",
      High: "background:rgba(234,88,12,0.14);color:#c2410c;border:1px solid rgba(234,88,12,0.35);",
      Medium: "background:rgba(37,99,235,0.12);color:#1d4ed8;border:1px solid rgba(37,99,235,0.3);",
      Low: "background:rgba(100,116,139,0.12);color:#475569;border:1px solid rgba(100,116,139,0.3);"
    };
    var style = map[priority] || map.Medium;
    return '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;' + style + '">' + esc(priority) + "</span>";
  }

  function statusBadge(status) {
    var map = {
      Completed: "background:rgba(16,185,129,0.14);color:#047857;border:1px solid rgba(16,185,129,0.35);",
      "In Progress": "background:rgba(37,99,235,0.14);color:#1d4ed8;border:1px solid rgba(37,99,235,0.35);",
      "On Hold": "background:rgba(245,158,11,0.16);color:#b45309;border:1px solid rgba(245,158,11,0.35);",
      Pending: "background:rgba(100,116,139,0.14);color:#334155;border:1px solid rgba(100,116,139,0.3);"
    };
    var style = map[status] || map.Pending;
    return '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;' + style + '">' + esc(status) + "</span>";
  }

  async function apiJson(url, opts) {
    var res = await fetch(url, opts || {});
    var data = {};
    try { data = await res.json(); } catch (e) {}
    if (!res.ok) {
      throw new Error(data.detail || data.message || "Request failed (" + res.status + ")");
    }
    return data;
  }

  // =========================================================================
  // 1. CLIENTS DIRECTORY PAGE
  // =========================================================================
  var _clientsCache = [];

  window.initClientsPage = async function () {
    await window.loadClientsDirectory();
  };

  window.loadClientsDirectory = async function () {
    var q = (document.getElementById("clientSearchInput") || {}).value || "";
    var activeOnly = !!(document.getElementById("clientActiveOnlyToggle") || {}).checked;
    var tbody = document.getElementById("clientsTableBody");
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:24px;color:var(--text-muted);">Loading clients...</td></tr>';

    try {
      var params = new URLSearchParams();
      if (q.trim()) params.set("search", q.trim());
      if (activeOnly) params.set("active_only", "true");
      var data = await apiJson("/api/v1/tasks/clients?" + params.toString());
      _clientsCache = data.clients || [];
      renderClientsTable(_clientsCache);
    } catch (err) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:24px;color:#b91c1c;">' + esc(err.message) + "</td></tr>";
    }
  };

  function renderClientsTable(list) {
    var tbody = document.getElementById("clientsTableBody");
    var countEl = document.getElementById("clientsCountBadge");
    if (countEl) countEl.textContent = list.length + " client(s)";
    if (!tbody) return;

    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:28px;color:var(--text-muted);">No clients found. Click <strong>Add Client</strong> to create one.</td></tr>';
      return;
    }

    tbody.innerHTML = list.map(function (c) {
      var badge = c.is_active
        ? '<span style="padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;background:rgba(16,185,129,0.14);color:#047857;">Active</span>'
        : '<span style="padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;background:rgba(100,116,139,0.16);color:#475569;">Inactive</span>';
      var toggleLabel = c.is_active ? "Deactivate" : "Activate";
      var toggleColor = c.is_active ? "#b45309" : "#047857";
      return (
        "<tr>" +
        '<td><strong>' + esc(c.name) + "</strong></td>" +
        '<td><div class="task-desc" style="font-size:12.5px;color:var(--text-muted);max-width:280px;">' + esc(c.address || "—") + "</div></td>" +
        "<td>" + esc(c.mobile || "—") + "</td>" +
        "<td>" + esc(c.email || "—") + "</td>" +
        "<td>" + badge + ' <span style="font-size:11.5px;color:var(--text-muted);margin-left:6px;">(' + (c.open_tasks || 0) + " open / " + (c.total_tasks || 0) + " total)</span></td>" +
        '<td style="white-space:nowrap;">' +
        '<button type="button" class="btn btn-secondary btn-sm" onclick="openClientModal(' + c.id + ')" style="margin-right:6px;"><i class="fa-solid fa-pen"></i> Edit</button>' +
        '<button type="button" class="btn btn-secondary btn-sm" onclick="toggleClientStatus(' + c.id + ')" style="color:' + toggleColor + ';">' + toggleLabel + "</button>" +
        "</td>" +
        "</tr>"
      );
    }).join("");
  }

  window.openClientModal = function (clientId) {
    var modal = document.getElementById("clientModal");
    if (!modal) return;
    var titleEl = document.getElementById("clientModalTitle");
    var idEl = document.getElementById("clientFormId");
    var nameEl = document.getElementById("clientFormName");
    var addrEl = document.getElementById("clientFormAddress");
    var mobEl = document.getElementById("clientFormMobile");
    var emailEl = document.getElementById("clientFormEmail");

    if (clientId) {
      var c = _clientsCache.find(function (x) { return x.id === clientId; });
      if (!c) return;
      if (titleEl) titleEl.textContent = "Edit Client";
      idEl.value = c.id;
      nameEl.value = c.name || "";
      addrEl.value = c.address || "";
      mobEl.value = c.mobile || "";
      emailEl.value = c.email || "";
    } else {
      if (titleEl) titleEl.textContent = "Add New Client";
      idEl.value = "";
      nameEl.value = "";
      addrEl.value = "";
      mobEl.value = "";
      emailEl.value = "";
    }
    setModalOpen("clientModal", true);
    nameEl.focus();
  };

  window.closeClientModal = function () {
    setModalOpen("clientModal", false);
  };

  window.saveClientForm = async function (event) {
    event.preventDefault();
    var idVal = (document.getElementById("clientFormId") || {}).value;
    var payload = {
      name: (document.getElementById("clientFormName") || {}).value || "",
      address: (document.getElementById("clientFormAddress") || {}).value || "",
      mobile: (document.getElementById("clientFormMobile") || {}).value || "",
      email: (document.getElementById("clientFormEmail") || {}).value || ""
    };
    try {
      if (idVal) {
        await apiJson("/api/v1/tasks/clients/" + idVal, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        showToast("Client updated successfully.");
      } else {
        await apiJson("/api/v1/tasks/clients", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        showToast("Client created successfully.");
      }
      window.closeClientModal();
      await window.loadClientsDirectory();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  window.toggleClientStatus = async function (clientId) {
    try {
      var res = await apiJson("/api/v1/tasks/clients/" + clientId + "/toggle-active", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      showToast(res.message || "Client status updated.");
      await window.loadClientsDirectory();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  // =========================================================================
  // 2. ALL TASKS PAGE
  // =========================================================================
  var _tasksCache = [];
  var _taskClientsAll = [];
  var _taskClientsActive = [];
  var _taskEmployees = [];
  var _currentDetailTaskId = null;

  window.initTasksPage = async function () {
    await Promise.all([loadTaskReferenceLists()]);
    await window.loadTasksList();
  };

  async function loadTaskReferenceLists() {
    try {
      var [cRes, eRes] = await Promise.all([
        apiJson("/api/v1/tasks/clients"),
        apiJson("/api/v1/tasks/employees")
      ]);
      _taskClientsAll = cRes.clients || [];
      _taskClientsActive = _taskClientsAll.filter(function (c) { return c.is_active; });
      _taskEmployees = eRes.employees || [];
      populateTaskSelects();
    } catch (err) {
      showToast("Could not load clients/employees: " + err.message, true);
    }
  }

  function populateTaskSelects() {
    var filterClient = document.getElementById("filterClientId");
    var filterEmp = document.getElementById("filterEmpId");
    var formClient = document.getElementById("taskFormClientId");
    var formEmp = document.getElementById("taskFormEmpId");
    var reassignEmp = document.getElementById("reassignNewEmpId");

    if (filterClient) {
      filterClient.innerHTML = '<option value="">All Clients</option>' +
        _taskClientsAll.map(function (c) { return '<option value="' + c.id + '">' + esc(c.name) + (c.is_active ? "" : " (Inactive)") + "</option>"; }).join("");
    }
    if (filterEmp) {
      filterEmp.innerHTML = '<option value="">All Employees</option>' +
        _taskEmployees.map(function (e) { return '<option value="' + e.id + '">' + esc(e.name) + " (" + esc(e.roll_number) + ")</option>"; }).join("");
    }
    if (formClient) {
      formClient.innerHTML = '<option value="">-- Select Active Client --</option>' +
        _taskClientsActive.map(function (c) { return '<option value="' + c.id + '">' + esc(c.name) + "</option>"; }).join("");
    }
    if (formEmp) {
      formEmp.innerHTML = '<option value="">-- Assign Employee --</option>' +
        _taskEmployees.map(function (e) { return '<option value="' + e.id + '">' + esc(e.name) + " (" + esc(e.roll_number) + ")</option>"; }).join("");
    }
    if (reassignEmp) {
      reassignEmp.innerHTML = '<option value="">-- Select New Employee --</option>' +
        _taskEmployees.map(function (e) { return '<option value="' + e.id + '">' + esc(e.name) + " (" + esc(e.roll_number) + ")</option>"; }).join("");
    }
  }

  window.loadTasksList = async function () {
    var tbody = document.getElementById("tasksTableBody");
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:24px;color:var(--text-muted);">Loading tasks...</td></tr>';

    var params = new URLSearchParams();
    var statusVal = (document.getElementById("filterStatus") || {}).value || "";
    var prioVal = (document.getElementById("filterPriority") || {}).value || "";
    var empVal = (document.getElementById("filterEmpId") || {}).value || "";
    var clientVal = (document.getElementById("filterClientId") || {}).value || "";
    var startVal = (document.getElementById("filterStartDate") || {}).value || "";
    var endVal = (document.getElementById("filterEndDate") || {}).value || "";
    var searchVal = (document.getElementById("filterTaskSearch") || {}).value || "";
    var overdueOnly = !!(document.getElementById("filterOverdueOnly") || {}).checked;

    if (statusVal) params.set("status", statusVal);
    if (prioVal) params.set("priority", prioVal);
    if (empVal) params.set("assigned_to_emp_id", empVal);
    if (clientVal) params.set("client_id", clientVal);
    if (startVal) params.set("start_date", startVal);
    if (endVal) params.set("end_date", endVal);
    if (searchVal.trim()) params.set("search", searchVal.trim());
    if (overdueOnly) params.set("overdue_only", "true");

    try {
      var data = await apiJson("/api/v1/tasks?" + params.toString());
      _tasksCache = data.tasks || [];
      renderTasksTable(_tasksCache);
    } catch (err) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:24px;color:#b91c1c;">' + esc(err.message) + "</td></tr>";
    }
  };

  window.resetTaskFilters = function () {
    ["filterStatus", "filterPriority", "filterEmpId", "filterClientId", "filterStartDate", "filterEndDate", "filterTaskSearch"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.value = "";
    });
    var ov = document.getElementById("filterOverdueOnly");
    if (ov) ov.checked = false;
    window.loadTasksList();
  };

  function renderTasksTable(list) {
    var tbody = document.getElementById("tasksTableBody");
    var countEl = document.getElementById("tasksCountBadge");
    if (countEl) countEl.textContent = list.length + " task(s)";
    if (!tbody) return;

    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:28px;color:var(--text-muted);">No matching tasks found. Click <strong>Create Task</strong> to assign one.</td></tr>';
      return;
    }

    tbody.innerHTML = list.map(function (t) {
      var rowStyle = t.is_overdue ? "background:rgba(220,38,38,0.05);" : "";
      var overdueTag = t.is_overdue
        ? '<span style="display:inline-block;margin-left:6px;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:800;background:#dc2626;color:#fff;">OVERDUE</span>'
        : "";
      var pct = Number(t.progress_percent || 0);
      var barColor = pct >= 100 ? "#10b981" : (t.is_overdue ? "#dc2626" : "#2563eb");
      var reassignBtn = t.status !== "Completed"
        ? '<button type="button" class="btn btn-secondary btn-sm" onclick="openReassignModal(' + t.id + ')" title="Reassign Employee" style="margin-right:4px;"><i class="fa-solid fa-user-gear"></i></button>'
        : "";

      return (
        '<tr style="' + rowStyle + '">' +
        "<td><strong>" + esc(t.title) + "</strong>" + overdueTag +
        '<div class="task-desc" style="font-size:12px;color:var(--text-muted);margin-top:2px;max-width:260px;">' + esc((t.description || "").slice(0, 110)) + ((t.description || "").length > 110 ? "..." : "") + "</div></td>" +
        "<td>" + esc(t.client_name) + "</td>" +
        "<td><strong>" + esc(t.assigned_to_name) + '</strong><div style="font-size:11px;color:var(--text-muted);">' + esc(t.assigned_to_code) + "</div></td>" +
        "<td>" + priorityBadge(t.priority) + "</td>" +
        "<td>" + statusBadge(t.status) + "</td>" +
        '<td style="min-width:110px;">' +
        '<div style="display:flex;align-items:center;gap:6px;"><div style="flex:1;height:7px;background:var(--border-color);border-radius:999px;overflow:hidden;"><div style="width:' + pct + '%;height:100%;background:' + barColor + ';"></div></div><span style="font-size:11.5px;font-weight:700;">' + pct + "%</span></div></td>" +
        '<td style="white-space:nowrap;font-size:12.5px;' + (t.is_overdue ? "color:#dc2626;font-weight:700;" : "") + '">' + esc(t.due_datetime || "—") + "</td>" +
        '<td style="white-space:nowrap;">' +
        '<button type="button" class="btn btn-secondary btn-sm" onclick="openTaskDetailModal(' + t.id + ')" title="View Details & Timeline" style="margin-right:4px;"><i class="fa-solid fa-eye"></i></button>' +
        '<button type="button" class="btn btn-secondary btn-sm" onclick="openTaskFormModal(' + t.id + ')" title="Edit Task" style="margin-right:4px;"><i class="fa-solid fa-pen"></i></button>' +
        reassignBtn +
        '<button type="button" class="btn btn-danger btn-sm" onclick="deleteTask(' + t.id + ')" title="Delete Task"><i class="fa-solid fa-trash"></i></button>' +
        "</td>" +
        "</tr>"
      );
    }).join("");
  }

  window.openTaskFormModal = function (taskId) {
    var modal = document.getElementById("taskFormModal");
    if (!modal) return;
    var titleHeader = document.getElementById("taskFormModalTitle");
    var idEl = document.getElementById("taskFormId");
    var clientEl = document.getElementById("taskFormClientId");
    var empGroup = document.getElementById("taskFormAssigneeGroup");
    var empEl = document.getElementById("taskFormEmpId");
    var titleEl = document.getElementById("taskFormTitle");
    var descEl = document.getElementById("taskFormDescription");
    var prioEl = document.getElementById("taskFormPriority");
    var dueEl = document.getElementById("taskFormDue");

    if (taskId) {
      var t = _tasksCache.find(function (x) { return x.id === taskId; });
      if (!t) return;
      if (titleHeader) titleHeader.textContent = "Edit Task #" + t.id;
      idEl.value = t.id;
      // Ensure inactive client appears if editing an older task
      var hasOpt = Array.prototype.some.call(clientEl.options, function (o) { return String(o.value) === String(t.client_id); });
      if (!hasOpt && t.client_id) {
        var opt = document.createElement("option");
        opt.value = t.client_id;
        opt.textContent = t.client_name + " (Inactive)";
        clientEl.appendChild(opt);
      }
      clientEl.value = String(t.client_id);
      if (empGroup) empGroup.style.display = "none";
      empEl.required = false;
      titleEl.value = t.title || "";
      descEl.value = t.description || "";
      prioEl.value = t.priority || "Medium";
      dueEl.value = t.due_iso || "";
    } else {
      if (titleHeader) titleHeader.textContent = "Create New Task";
      idEl.value = "";
      populateTaskSelects();
      if (empGroup) empGroup.style.display = "block";
      empEl.required = true;
      titleEl.value = "";
      descEl.value = "";
      prioEl.value = "Medium";
      var d = new Date(Date.now() + 24 * 3600 * 1000);
      d.setHours(18, 0, 0, 0);
      dueEl.value = d.toISOString().slice(0, 16);
    }
    setModalOpen("taskFormModal", true);
  };

  window.closeTaskFormModal = function () {
    setModalOpen("taskFormModal", false);
  };

  window.saveTaskForm = async function (event) {
    event.preventDefault();
    var idVal = (document.getElementById("taskFormId") || {}).value;
    var clientVal = Number((document.getElementById("taskFormClientId") || {}).value);
    var empVal = Number((document.getElementById("taskFormEmpId") || {}).value);
    var titleVal = (document.getElementById("taskFormTitle") || {}).value || "";
    var descVal = (document.getElementById("taskFormDescription") || {}).value || "";
    var prioVal = (document.getElementById("taskFormPriority") || {}).value || "Medium";
    var dueVal = (document.getElementById("taskFormDue") || {}).value || "";

    try {
      if (idVal) {
        await apiJson("/api/v1/tasks/" + idVal, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            client_id: clientVal,
            title: titleVal,
            description: descVal,
            priority: prioVal,
            due_datetime: dueVal
          })
        });
        showToast("Task updated successfully.");
      } else {
        await apiJson("/api/v1/tasks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            client_id: clientVal,
            assigned_to_emp_id: empVal,
            title: titleVal,
            description: descVal,
            priority: prioVal,
            due_datetime: dueVal
          })
        });
        showToast("Task created and assigned.");
      }
      window.closeTaskFormModal();
      await window.loadTasksList();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  window.openReassignModal = function (taskId) {
    var t = _tasksCache.find(function (x) { return x.id === taskId; });
    if (!t) return;
    document.getElementById("reassignTaskId").value = t.id;
    document.getElementById("reassignTaskSummary").textContent = t.title + " (Currently: " + t.assigned_to_name + ")";
    document.getElementById("reassignNewEmpId").value = "";
    document.getElementById("reassignRemark").value = "";
    setModalOpen("reassignModal", true);
  };

  window.closeReassignModal = function () {
    setModalOpen("reassignModal", false);
  };

  window.submitReassignForm = async function (event) {
    event.preventDefault();
    var taskId = document.getElementById("reassignTaskId").value;
    var newEmpId = Number(document.getElementById("reassignNewEmpId").value);
    var remark = document.getElementById("reassignRemark").value || "";
    if (!newEmpId) {
      showToast("Please select a target employee.", true);
      return;
    }
    try {
      var res = await apiJson("/api/v1/tasks/" + taskId + "/reassign", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ new_emp_id: newEmpId, remark: remark })
      });
      showToast(res.message || "Task reassigned.");
      window.closeReassignModal();
      await window.loadTasksList();
      if (_currentDetailTaskId && Number(_currentDetailTaskId) === Number(taskId)) {
        await window.openTaskDetailModal(taskId);
      }
    } catch (err) {
      showToast(err.message, true);
    }
  };

  window.openTaskDetailModal = async function (taskId) {
    _currentDetailTaskId = taskId;
    var modal = setModalOpen("taskDetailModal", true);
    if (!modal) return;
    var body = document.getElementById("taskDetailBody");
    body.innerHTML = '<p style="color:var(--text-muted);padding:16px 0;">Loading task details...</p>';

    try {
      var data = await apiJson("/api/v1/tasks/" + taskId);
      var t = data.task;
      var cl = t.client || {};
      var pct = Number(t.progress_percent || 0);
      var logsHtml = (t.activity_logs || []).map(function (l) {
        var changeStr = (l.old_value || l.new_value)
          ? ('<div style="font-size:12px;margin-top:2px;color:var(--text-primary);">' +
            (l.old_value ? ('<span style="color:var(--text-muted);">' + esc(l.old_value) + "</span> &rarr; ") : "") +
            "<strong>" + esc(l.new_value || "") + "</strong></div>")
          : "";
        var remarkStr = l.remark
          ? ('<div class="task-activity-remark" style="font-size:12.5px;color:var(--text-muted);margin-top:4px;">' + esc(l.remark) + "</div>")
          : "";
        return (
          '<div style="padding:10px 12px;border-left:3px solid var(--accent-primary);background:var(--bg-subtle);border-radius:6px;margin-bottom:8px;">' +
          '<div style="display:flex;justify-content:space-between;gap:8px;font-size:11.5px;color:var(--text-muted);">' +
          '<span><strong>' + esc(l.actor_name || l.updated_by_role) + "</strong> &bull; <code>" + esc(l.action_type) + "</code></span>" +
          "<span>" + esc(l.timestamp) + "</span></div>" +
          changeStr +
          remarkStr +
          "</div>"
        );
      }).join("") || '<p style="color:var(--text-muted);font-size:12.5px;">No activity logs yet.</p>';

      body.innerHTML =
        '<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px;">' +
        '<h3 style="margin:0;">' + esc(t.title) + "</h3>" +
        '<div style="display:flex;gap:6px;align-items:center;">' + priorityBadge(t.priority) + " " + statusBadge(t.status) + "</div></div>" +
        '<p class="task-desc" style="color:var(--text-muted);font-size:13.5px;margin-bottom:14px;">' + esc(t.description || "No description provided.") + "</p>" +
        '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-bottom:16px;">' +
        '<div style="padding:12px;background:var(--bg-subtle);border-radius:8px;border:1px solid var(--border-color);">' +
        '<div style="font-size:11px;font-weight:800;text-transform:uppercase;color:var(--text-muted);margin-bottom:4px;">Client Details</div>' +
        "<div><strong>" + esc(cl.name || t.client_name) + "</strong></div>" +
        '<div style="font-size:12.5px;color:var(--text-muted);">' + esc(cl.mobile || "—") + (cl.email ? " &bull; " + esc(cl.email) : "") + "</div>" +
        '<div class="task-desc" style="font-size:12px;color:var(--text-muted);margin-top:4px;">' + esc(cl.address || "") + "</div></div>" +
        '<div style="padding:12px;background:var(--bg-subtle);border-radius:8px;border:1px solid var(--border-color);">' +
        '<div style="font-size:11px;font-weight:800;text-transform:uppercase;color:var(--text-muted);margin-bottom:4px;">Assignment &amp; Progress</div>' +
        "<div><strong>" + esc(t.assigned_to_name) + "</strong> (" + esc(t.assigned_to_code) + ")</div>" +
        '<div style="font-size:12.5px;color:var(--text-muted);margin-top:2px;">Due: ' + esc(t.due_datetime) + (t.completed_at ? "<br>Completed: " + esc(t.completed_at) : "") + "</div>" +
        '<div style="margin-top:8px;display:flex;align-items:center;gap:8px;"><div style="flex:1;height:8px;background:var(--border-color);border-radius:999px;overflow:hidden;"><div style="width:' + pct + '%;height:100%;background:var(--accent-primary);"></div></div><strong>' + pct + "%</strong></div></div>" +
        "</div>" +
        '<form onsubmit="submitAdminActivity(event, ' + t.id + ')" style="padding:12px;background:var(--bg-subtle);border-radius:8px;border:1px solid var(--border-color);margin-bottom:16px;">' +
        '<div style="font-size:12px;font-weight:700;margin-bottom:8px;">Admin Update Status / Progress / Remark</div>' +
        '<div style="display:grid;grid-template-columns:1fr 110px 2fr auto;gap:8px;align-items:end;">' +
        '<div><label style="font-size:11px;">Status</label><select id="admActStatus" class="form-control">' +
        ["Pending", "In Progress", "On Hold", "Completed"].map(function (s) {
          return '<option value="' + s + '"' + (t.status === s ? " selected" : "") + ">" + s + "</option>";
        }).join("") + "</select></div>" +
        '<div><label style="font-size:11px;">Progress %</label><input type="number" id="admActProgress" class="form-control" min="0" max="100" value="' + pct + '"></div>' +
        '<div><label style="font-size:11px;">Remark</label><input type="text" id="admActRemark" class="form-control" placeholder="Optional audit remark..."></div>' +
        '<button type="submit" class="btn btn-primary btn-sm" style="height:38px;">Update</button>' +
        "</div></form>" +
        '<div style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--text-muted);margin-bottom:8px;">Activity Timeline</div>' +
        '<div style="max-height:260px;overflow-y:auto;">' + logsHtml + "</div>";
    } catch (err) {
      body.innerHTML = '<p style="color:#b91c1c;">' + esc(err.message) + "</p>";
    }
  };

  window.closeTaskDetailModal = function () {
    _currentDetailTaskId = null;
    setModalOpen("taskDetailModal", false);
  };

  window.submitAdminActivity = async function (event, taskId) {
    event.preventDefault();
    var statusVal = document.getElementById("admActStatus").value;
    var progVal = Number(document.getElementById("admActProgress").value);
    var remVal = document.getElementById("admActRemark").value || "";
    try {
      await apiJson("/api/v1/tasks/" + taskId + "/activity", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: statusVal, progress_percent: progVal, remark: remVal })
      });
      showToast("Task activity logged.");
      await window.openTaskDetailModal(taskId);
      await window.loadTasksList();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  // =========================================================================
  // 3. TASK REPORTS PAGE
  // =========================================================================
  window.initTaskReportsPage = async function () {
    try {
      var [cRes, eRes] = await Promise.all([
        apiJson("/api/v1/tasks/clients"),
        apiJson("/api/v1/tasks/employees")
      ]);
      var fc = document.getElementById("repFilterClient");
      var fe = document.getElementById("repFilterEmp");
      if (fc) {
        fc.innerHTML = '<option value="">All Clients</option>' +
          (cRes.clients || []).map(function (c) { return '<option value="' + c.id + '">' + esc(c.name) + "</option>"; }).join("");
      }
      if (fe) {
        fe.innerHTML = '<option value="">All Employees</option>' +
          (eRes.employees || []).map(function (e) { return '<option value="' + e.id + '">' + esc(e.name) + " (" + esc(e.roll_number) + ")</option>"; }).join("");
      }
    } catch (e) {}
    await window.loadTaskReports();
  };

  function buildReportParams() {
    var params = new URLSearchParams();
    var s = (document.getElementById("repStartDate") || {}).value || "";
    var e = (document.getElementById("repEndDate") || {}).value || "";
    var c = (document.getElementById("repFilterClient") || {}).value || "";
    var emp = (document.getElementById("repFilterEmp") || {}).value || "";
    if (s) params.set("start_date", s);
    if (e) params.set("end_date", e);
    if (c) params.set("client_id", c);
    if (emp) params.set("assigned_to_emp_id", emp);
    return params;
  }

  window.loadTaskReports = async function () {
    var params = buildReportParams();
    try {
      var data = await apiJson("/api/v1/tasks/reports/summary?" + params.toString());
      var sum = data.summary || {};
      var mapIds = {
        repTotal: sum.total || 0,
        repPending: sum.pending || 0,
        repInProgress: sum.in_progress || 0,
        repOnHold: sum.on_hold || 0,
        repCompleted: sum.completed || 0,
        repOverdue: sum.overdue || 0
      };
      Object.keys(mapIds).forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.textContent = mapIds[id];
      });

      var empTbody = document.getElementById("repEmployeeBody");
      var empRows = data.employee_workload || [];
      if (empTbody) {
        empTbody.innerHTML = empRows.length
          ? empRows.map(function (r) {
              return (
                "<tr>" +
                "<td><strong>" + esc(r.employee_name) + '</strong> <span style="font-size:11.5px;color:var(--text-muted);">(' + esc(r.roll_number) + ")</span></td>" +
                "<td>" + esc(r.department || "—") + "</td>" +
                "<td><strong>" + r.assigned + "</strong></td>" +
                "<td>" + r.pending + "</td>" +
                "<td>" + r.in_progress + "</td>" +
                "<td>" + r.on_hold + "</td>" +
                '<td style="color:#047857;font-weight:700;">' + r.completed + "</td>" +
                '<td style="' + (r.overdue > 0 ? "color:#dc2626;font-weight:800;" : "") + '">' + r.overdue + "</td>" +
                "<td><strong>" + r.completion_rate + "%</strong></td>" +
                "</tr>"
              );
            }).join("")
          : '<tr><td colspan="9" style="text-align:center;padding:22px;color:var(--text-muted);">No employee workload records found.</td></tr>';
      }

      var clientWrap = document.getElementById("repClientHistoryWrap");
      var clients = data.client_history || [];
      if (clientWrap) {
        clientWrap.innerHTML = clients.length
          ? clients.map(function (cl) {
              var rowsHtml = cl.tasks.map(function (t) {
                return (
                  "<tr>" +
                  "<td><strong>" + esc(t.title) + "</strong>" + (t.is_overdue ? ' <span style="color:#dc2626;font-size:10px;font-weight:800;">OVERDUE</span>' : "") + "</td>" +
                  "<td>" + esc(t.assigned_to_name) + " (" + esc(t.assigned_to_code) + ")</td>" +
                  "<td>" + priorityBadge(t.priority) + "</td>" +
                  "<td>" + statusBadge(t.status) + " (" + t.progress_percent + "%)</td>" +
                  "<td>" + esc(t.due_datetime || "—") + "</td>" +
                  "<td>" + esc(t.completed_at || "—") + "</td>" +
                  "</tr>"
                );
              }).join("");
              return (
                '<div style="border:1px solid var(--border-color);border-radius:10px;padding:14px;margin-bottom:14px;background:var(--bg-card);">' +
                '<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px;">' +
                '<div><strong>' + esc(cl.client_name) + '</strong> <span style="font-size:12px;color:var(--text-muted);">' + esc(cl.mobile || "") + (cl.email ? " &bull; " + esc(cl.email) : "") + "</span></div>" +
                '<div style="font-size:12px;">Total: <strong>' + cl.total + "</strong> &bull; Open: <strong>" + cl.open + '</strong> &bull; Completed: <strong style="color:#047857;">' + cl.completed + "</strong>" + (cl.overdue ? ' &bull; Overdue: <strong style="color:#dc2626;">' + cl.overdue + "</strong>" : "") + "</div></div>" +
                '<div class="table-responsive"><table class="data-table"><thead><tr><th>Task</th><th>Assigned To</th><th>Priority</th><th>Status</th><th>Due</th><th>Completed At</th></tr></thead><tbody>' + rowsHtml + "</tbody></table></div></div>"
              );
            }).join("")
          : '<div style="text-align:center;padding:24px;color:var(--text-muted);">No client task history matches the current filters.</div>';
      }
    } catch (err) {
      showToast(err.message, true);
    }
  };

  window.exportTaskReportFile = function (format) {
    var params = buildReportParams();
    params.set("export_format", format || "csv");
    window.location.href = "/api/v1/tasks/reports/export?" + params.toString();
  };

  window.deleteTask = async function (taskId) {
    var t = _tasksCache.find(function (x) { return x.id === taskId; });
    var label = t ? ('"' + t.title + '"') : ('#' + taskId);
    if (!window.confirm("Delete task " + label + "? This removes the task and notifies the assigned employee.")) {
      return;
    }
    try {
      await apiJson("/api/v1/tasks/" + taskId, { method: "DELETE" });
      showToast("Task deleted");
      await loadTasksList();
    } catch (err) {
      showToast(err.message, true);
    }
  };
})();
