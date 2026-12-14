"use strict";

const element = id => document.getElementById(id);
const fields = form => Object.fromEntries(new FormData(form));
const sectionNames = ["tasks", "categories", "statistics", "account"];
const priorities = {1: "Низкий", 2: "Обычный", 3: "Высокий"};
let tokens = null;
let refreshRequest = null;
let registration = false;
let categories = [];
let editingTask = null;
let editingCategory = null;
let offset = 0;
let taskRequest = 0;
let statisticsRequest = 0;
let estimateRequest = 0;

function notify(message, error = false) {
    element("notice").textContent = message;
    element("notice").toggleAttribute("data-error", error);
}

async function request(path, method, data, access) {
    const headers = {};
    if (access) headers.Authorization = "Bearer " + access;
    if (data !== undefined) headers["Content-Type"] = "application/json";
    let response;
    try {
        response = await fetch("/api/v1" + path, {
            method, headers, body: JSON.stringify(data)
        });
    } catch {
        throw new Error("Сервер недоступен. Проверьте соединение.");
    }
    if (response.ok && response.headers.get("Content-Type")?.startsWith("text/csv")) {
        return response.blob();
    }
    const result = response.status === 204 ? null : await response.json();
    if (!response.ok) {
        const detail = result?.detail;
        const message = Array.isArray(detail)
            ? detail.map(issue => issue.loc.at(-1) + " — " + issue.msg).join("; ")
            : detail || "Ошибка сервера " + response.status;
        throw Object.assign(new Error(message), {status: response.status});
    }
    return result;
}

function withSessionLock(action) {
    return navigator.locks
        ? navigator.locks.request("py-todo-session", action)
        : action();
}

function refreshBrowserSession() {
    if (!refreshRequest) {
        refreshRequest = withSessionLock(() => request("/auth/session", "PUT"))
            .then(result => { tokens = result; })
            .finally(() => { refreshRequest = null; });
    }
    return refreshRequest;
}

async function api(path, method = "GET", data) {
    const access = tokens?.access_token;
    try {
        return await request(path, method, data, access);
    } catch (error) {
        if (error.status !== 401 || !tokens) throw error;
        if (access === tokens.access_token) {
            try {
                await refreshBrowserSession();
            } catch (refreshError) {
                if (refreshError.status !== 401) throw refreshError;
                showAuth();
                throw new Error("Сессия истекла. Войдите снова.");
            }
        }
        return request(path, method, data, tokens.access_token);
    }
}

async function run(action, target = null, onError = null) {
    if (target?.disabled) return;
    if (target) target.disabled = true;
    try {
        await action();
    } catch (error) {
        if (onError) onError(error.message);
        else notify(error.message, true);
    } finally {
        if (target) target.disabled = false;
    }
}

function onSubmit(id, action, onError = null) {
    element(id).addEventListener("submit", event => {
        event.preventDefault();
        const data = fields(event.currentTarget);
        void run(() => action(data), event.submitter, onError);
    });
}

function button(label, action, accessibleName = label) {
    const node = document.createElement("button");
    node.type = "button";
    node.textContent = label;
    node.setAttribute("aria-label", accessibleName);
    node.addEventListener("click", () => void run(action, node));
    return node;
}

function text(tag, value, className = "") {
    const node = document.createElement(tag);
    node.textContent = value;
    node.className = className;
    return node;
}

function icon(name) {
    const namespace = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(namespace, "svg");
    const use = document.createElementNS(namespace, "use");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    use.setAttribute("href", "#icon-" + name);
    svg.append(use);
    return svg;
}

const deadlineFormat = new Intl.DateTimeFormat("ru", {
    day: "numeric", month: "short", year: "numeric"
});

function taskDeadline(task) {
    const node = text("span", "", "task-date");
    if (!task.due_date) {
        node.textContent = "Без срока";
        return node;
    }
    const date = new Date(task.due_date + "T00:00:00");
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const clock = task.due_time?.slice(0, 5);
    const deadline = clock ? new Date(task.due_date + "T" + clock) : date;
    const comparison = clock ? now : today;
    const overdue = !task.completed && deadline < comparison;
    const label = overdue ? "Просрочено: " : "Срок: ";
    let when = date.getTime() === today.getTime() ? "Сегодня" : deadlineFormat.format(date);
    if (clock) when += ", " + clock;
    const time = text("time", when);
    time.dateTime = clock ? task.due_date + "T" + clock : task.due_date;
    if (overdue) node.classList.add("overdue");
    node.append(label, time);
    return node;
}

function params(values) {
    return new URLSearchParams(
        Object.entries(values).filter(([, value]) => value !== "")
    );
}

function setAuthMode(mode) {
    registration = mode;
    element("names").hidden = !mode;
    element("names").disabled = !mode;
    element("auth-heading").textContent = mode ? "Регистрация" : "Вход";
    element("auth-submit").textContent = mode ? "Зарегистрироваться" : "Войти";
    element("auth-mode").textContent = mode ? "Уже есть аккаунт" : "Создать аккаунт";
    element("auth-error").textContent = "";
    element("auth-form").elements.password.autocomplete =
        mode ? "new-password" : "current-password";
}

function showAuth() {
    tokens = null;
    clearInterval(reminderTimer);
    reminderRequest++;
    element("reminders").replaceChildren();
    categories = [];
    taskRequest++;
    statisticsRequest++;
    estimateRequest++;
    offset = 0;
    element("task-dialog").close();
    element("navigation").hidden = true;
    sectionNames.forEach(id => { element(id).hidden = true; });
    document.body.dataset.session = "signed-out";
    element("session-progress").hidden = true;
    element("auth").hidden = false;
    element("auth-form").reset();
    element("task-form").reset();
    element("password-form").reset();
    element("download-form").reset();
    element("filters").reset();
    element("dates").reset();
    element("task-list").replaceChildren();
    element("task-empty").hidden = true;
    element("task-count").textContent = "";
    element("category-list").replaceChildren();
    element("profile").textContent = "";
    resetCategory();
    setAuthMode(false);
    element("auth-heading").focus();
}

async function showSection(id) {
    sectionNames.forEach(name => { element(name).hidden = name !== id; });
    for (const control of element("navigation").querySelectorAll("[data-section]")) {
        if (control.dataset.section === id) control.setAttribute("aria-current", "page");
        else control.removeAttribute("aria-current");
    }
    element(id).querySelector("h1").focus();
    if (id === "tasks") {
        await loadCategories();
        await loadTasks();
    }
    if (id === "categories") await loadCategories();
    if (id === "statistics") await loadStatistics();
}

function setOptions(select, list, emptyLabel) {
    const previous = select.value;
    select.replaceChildren(new Option(emptyLabel, ""));
    list.forEach(category => select.add(new Option(category.name, category.id)));
    select.value = list.some(category => category.id === previous) ? previous : "";
}

async function loadCategories() {
    const feedback = element("categories-feedback");
    const retry = element("retry-categories");
    const list = element("category-list");
    feedback.textContent = "Загружаем категории…";
    retry.hidden = true;
    list.replaceChildren();
    try {
        categories = await api("/categories");
    } catch (error) {
        categories = [];
        setOptions(element("filters").elements.category_id, categories, "Все категории");
        setOptions(element("task-form").elements.category_id, categories, "Без категории");
        feedback.textContent = "Не удалось загрузить категории. " + error.message;
        retry.hidden = false;
        return;
    }
    feedback.textContent = "";
    setOptions(element("filters").elements.category_id, categories, "Все категории");
    setOptions(element("task-form").elements.category_id, categories, "Без категории");
    if (!categories.length) {
        list.append(text("li", "Категорий пока нет.", "empty-state"));
    }
    for (const category of categories) {
        const card = text("li", "", "card category-row");
        const actions = text("div", "", "actions category-actions");
        actions.append(
            button("Переименовать", () => editCategory(category),
                "Переименовать категорию " + category.name),
            button("Удалить", async () => {
                if (!confirm("Удалить категорию? Задачи останутся без категории.")) return;
                await api("/categories/" + category.id, "DELETE");
                if (editingCategory === category.id) resetCategory();
                await loadCategories();
            }, "Удалить категорию " + category.name)
        );
        actions.firstElementChild.classList.add("quiet-button");
        actions.lastElementChild.classList.add("quiet-button", "danger-button");
        card.append(text("h2", category.name), actions);
        list.append(card);
    }
}

function editCategory(category) {
    editingCategory = category.id;
    const form = element("category-form");
    form.elements.name.value = category.name;
    form.querySelector(".primary").textContent = "Сохранить название";
    element("cancel-category").hidden = false;
    form.elements.name.focus();
}

function resetCategory() {
    editingCategory = null;
    element("category-form").reset();
    element("category-form").querySelector(".primary").textContent =
        "Добавить категорию";
    element("cancel-category").hidden = true;
}

async function loadTasks() {
    const serial = ++taskRequest;
    const query = fields(element("filters"));
    const limit = Number(query.limit);
    query.offset = offset;
    const feedback = element("tasks-feedback");
    const list = element("task-list");
    const retry = element("retry-tasks");
    feedback.textContent = "Загружаем задачи…";
    retry.hidden = true;
    element("task-results").setAttribute("aria-busy", "true");
    element("task-empty").hidden = true;
    let page;
    try {
        page = await api("/tasks?" + params(query));
    } catch (error) {
        if (serial !== taskRequest) return;
        feedback.textContent = "Не удалось загрузить задачи. " + error.message;
        retry.hidden = false;
        list.hidden = true;
        element("pager").hidden = true;
        element("task-count").textContent = "";
        return;
    } finally {
        if (serial === taskRequest) {
            element("task-results").removeAttribute("aria-busy");
        }
    }
    if (serial !== taskRequest) return;
    feedback.textContent = "";
    list.hidden = false;
    if (offset > 0 && !page.items.length) {
        offset = Math.max(0, Math.ceil(page.total / limit) - 1) * limit;
        return loadTasks();
    }
    const hasFilters = query.search.trim() !== "" || query.completed !== "" || query.category_id !== "";
    element("task-count").textContent =
        (hasFilters ? "Найдено: " : "Всего задач: ") + page.total;
    element("pager").hidden = page.total <= limit;
    element("previous").disabled = offset === 0;
    element("next").disabled = offset + limit >= page.total;
    element("page-number").textContent = "Страница " + (offset / limit + 1);
    list.replaceChildren(...renderTasks(page.items, query.sort));
    element("task-empty").hidden = page.items.length > 0;
    element("empty-title").textContent =
        hasFilters ? "Ничего не найдено" : "Задач пока нет";
    element("empty-detail").textContent = hasFilters
        ? "Попробуйте другой запрос или сбросьте фильтры."
        : "Нажмите «Новая задача».";
    element("reset-filters").hidden = !hasFilters;
}

function renderTasks(tasks, sort) {
    if (sort !== "due") return tasks.map(taskCard);

    const groups = new Map([
        ["Просрочено", []],
        ["Сегодня", []],
        ["Предстоит", []],
        ["Без срока", []],
        ["Выполнено", []],
    ]);
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());

    for (const task of tasks) {
        let group = "Без срока";
        if (task.completed) {
            group = "Выполнено";
        } else if (task.due_date) {
            const date = new Date(task.due_date + "T00:00:00");
            const deadline = new Date(
                task.due_date + "T" + (task.due_time || "23:59:59")
            );
            if (deadline < now) group = "Просрочено";
            else if (date.getTime() === today.getTime()) group = "Сегодня";
            else group = "Предстоит";
        }
        groups.get(group).push(task);
    }

    const rows = [];
    for (const [label, items] of groups) {
        if (!items.length) continue;
        const heading = text("li", label, "task-group-heading");
        heading.setAttribute("role", "heading");
        heading.setAttribute("aria-level", "2");
        rows.push(heading, ...items.map(taskCard));
    }
    return rows;
}

function restoreTaskFocus(taskId, selector = ".task-status") {
    const row = Array.from(element("task-list").children)
        .find(node => node.dataset.taskId === taskId);
    const target = row?.querySelector(selector)
        ?? element("task-list").querySelector(".task-status")
        ?? element("new-task");
    target.focus();
}

function taskCard(task) {
    const row = text("li", "", "card task-row" + (task.completed ? " is-done" : ""));
    row.dataset.taskId = task.id;
    const category = categories.find(item => item.id === task.category_id);
    const detail = text("div", "", "task-detail");
    detail.append(text("h2", task.title));
    if (task.description) {
        detail.append(text("p", task.description, "task-description"));
    }
    const context = category?.name || "Без категории";
    const meta = task.completed ? context + " · Выполнена" : context;
    detail.append(text("p", meta, "task-category"));

    const priority = text("span", "Приоритет: " + priorities[task.priority],
        "task-priority" + (task.priority === 3 ? " high" : ""));
    const schedule = text("div", "", "task-schedule");
    schedule.append(taskDeadline(task), priority);

    const status = button("", async () => {
        await api("/tasks/" + task.id + "/status", "PUT",
            {completed: !task.completed});
        void loadReminders();
        await loadTasks();
        restoreTaskFocus(task.id);
    }, "Выполнение задачи «" + task.title + "»");
    status.classList.add("task-status");
    status.setAttribute("aria-pressed", String(task.completed));
    status.title = task.completed ? "Вернуть в работу" : "Выполнить";
    const mark = text("span", "", "status-mark");
    if (task.completed) mark.append(icon("check"));
    status.append(mark);

    const edit = button("Изменить", () => openTask(task),
        "Изменить задачу " + task.title);
    edit.classList.add("quiet-button", "edit-task");
    const remove = button("Удалить", async () => {
        if (!confirm("Удалить задачу «" + task.title + "»?")) return;
        const nextId = row.nextElementSibling?.dataset.taskId
            || row.previousElementSibling?.dataset.taskId;
        await api("/tasks/" + task.id, "DELETE");
        void loadReminders();
        await loadTasks();
        restoreTaskFocus(nextId);
    }, "Удалить задачу " + task.title);
    remove.classList.add("quiet-button", "danger-button");

    const actions = text("div", "", "actions task-controls");
    actions.append(edit, remove);
    row.append(status, detail, schedule, actions);
    return row;
}

function estimateText(result) {
    if (result.minutes === null) return "Для прогноза выполните хотя бы одну задачу.";
    const source = result.source === "category" ? "категория" : "вся история";
    return "Оценка: " + result.minutes + " мин. · Примеров: "
        + result.samples + " · " + source;
}

async function loadEstimate() {
    const serial = ++estimateRequest;
    const category = element("task-form").elements.category_id.value;
    const node = element("task-estimate");
    node.textContent = "Считаем прогноз…";
    try {
        const result = await api("/predictions/duration?" + params({category_id: category}));
        if (serial === estimateRequest) node.textContent = estimateText(result);
    } catch (error) {
        if (serial === estimateRequest) node.textContent = error.message;
    }
}

function openTask(task = null) {
    editingTask = task?.id ?? null;
    element("task-form").reset();
    element("dialog-heading").textContent = task ? "Изменение задачи" : "Новая задача";
    element("dialog-error").textContent = "";
    if (task) {
        const inputs = element("task-form").elements;
        for (const name of ["title", "description", "category_id", "priority", "due_date", "due_time"]) {
            const value = task[name] ?? "";
            inputs[name].value = name === "due_time" ? value.slice(0, 5) : value;
        }
    }
    element("intervals").replaceChildren();
    for (const minutes of task?.reminder_minutes ?? []) addReminder(minutes);
    updateReminderButton();
    element("task-dialog").showModal();
    void loadEstimate();
}

async function loadStatistics() {
    const serial = ++statisticsRequest;
    const query = params(fields(element("dates")));
    const feedback = element("statistics-feedback");
    const panels = [element("stats-panel"), element("estimate-panel")];
    const retry = element("retry-statistics");
    feedback.textContent = "Загружаем статистику…";
    retry.hidden = true;
    panels.forEach(panel => { panel.hidden = true; });
    try {
        const [stats, estimate] = await Promise.all([
            api("/statistics?" + query), api("/predictions/duration")
        ]);
        if (serial !== statisticsRequest) return;
        element("metric-all").textContent = stats.tasks_created;
        element("metric-done").textContent = stats.tasks_completed;
        element("metric-rate").textContent = stats.tasks_completed_rate + "%";
        element("metric-progress").value = stats.tasks_completed_rate;
        element("history-estimate").textContent = estimateText(estimate);
        feedback.textContent = "";
        panels.forEach(panel => { panel.hidden = false; });
    } catch (error) {
        if (serial !== statisticsRequest) return;
        feedback.textContent = "Не удалось загрузить статистику. " + error.message;
        retry.hidden = false;
    }
}

function bindClick(id, action) {
    const node = element(id);
    node.addEventListener("click", () => void run(action, node));
}

const theme = element("light-theme");
try { theme.checked = localStorage.getItem("todo-theme") !== "dark"; } catch {
    theme.checked = true;
}
function setTheme() {
    document.documentElement.dataset.theme = theme.checked ? "light" : "dark";
    try { localStorage.setItem("todo-theme", document.documentElement.dataset.theme); }
    catch {}
}
theme.addEventListener("change", setTheme);
setTheme();

bindClick("auth-mode", () => {
    setAuthMode(!registration);
    notify("");
});
async function showAccount() {
    const profile = await api("/users/me");
    element("profile").textContent =
        profile.first_name + " " + profile.last_name + " · " + profile.login;
    document.body.dataset.session = "active";
    element("session-progress").hidden = true;
    element("auth").hidden = true;
    element("navigation").hidden = false;
    element("auth-form").reset();
    notify("");
    const section = location.hash.slice(1);
    const target = sectionNames.includes(section) ? section : "tasks";
    if (!location.hash) history.replaceState(null, "", "#tasks");
    await run(() => showSection(target));
    if (tokens) {
        void loadReminders();
        reminderTimer = setInterval(loadReminders, 15000);
    }
}

onSubmit("auth-form", async data => {
    element("auth-error").textContent = "";
    const {remember_me: remember, ...credentials} = data;
    if (registration) await request("/auth/register", "POST", credentials);
    tokens = await withSessionLock(() => request("/auth/session", "POST", {
        login: credentials.login,
        password: credentials.password,
        remember_me: remember === "on"
    }));
    await showAccount();
}, message => {
    element("auth-error").textContent = message;
});

async function restoreAccount() {
    try {
        await refreshBrowserSession();
        await showAccount();
    } catch (error) {
        showAuth();
        if (error.status !== 401) notify(error.message, true);
    }
}

window.addEventListener("hashchange", () => {
    const section = location.hash.slice(1) || "tasks";
    if (!tokens || !sectionNames.includes(section)) return;
    notify("");
    void run(() => showSection(section));
});

bindClick("retry-tasks", async () => {
    await loadTasks();
    if (element("retry-tasks").hidden) restoreTaskFocus();
});
bindClick("retry-categories", loadCategories);
bindClick("retry-statistics", async () => {
    await loadStatistics();
    if (element("retry-statistics").hidden) element("dates").elements.from.focus();
});

const filters = element("filters");
filters.addEventListener("submit", event => event.preventDefault());
filters.addEventListener("input", () => {
    offset = 0;
    void loadTasks();
});
for (const [id, delta] of [["next", 1], ["previous", -1]]) {
    element(id).addEventListener("click", () => void run(async () => {
        offset += delta * Number(element("filters").elements.limit.value);
        await loadTasks();
    }));
}
element("task-form").elements.category_id.addEventListener("change", loadEstimate);
element("task-form").elements.due_date.addEventListener("change", event => {
    if (!event.currentTarget.value) {
        element("task-form").elements.due_time.value = "";
    }
});
bindClick("new-task", () => openTask());
bindClick("reset-filters", async () => {
    element("filters").reset();
    offset = 0;
    await loadTasks();
    element("filters").elements.completed.focus();
});
bindClick("close-task", () => element("task-dialog").close());
bindClick("cancel-category", resetCategory);
onSubmit("category-form", async data => {
    const path = editingCategory ? "/categories/" + editingCategory : "/categories";
    await api(path, editingCategory ? "PATCH" : "POST", data);
    resetCategory();
    await loadCategories();
    notify("Категория сохранена.");
});
onSubmit("task-form", async data => {
    for (const field of ["category_id", "description", "due_date", "due_time"]) {
        data[field] = data[field].trim() || null;
    }
    data.priority = Number(data.priority);
    data.reminder_minutes = Array.from(element("intervals").children, row =>
        Number(row.querySelector("input").value) * Number(row.querySelector("select").value)
    );
    const taskId = editingTask;
    const path = taskId ? "/tasks/" + taskId : "/tasks";
    await api(path, taskId ? "PATCH" : "POST", data);
    void loadReminders();
    if (!taskId) offset = 0;
    element("task-dialog").close();
    notify("Задача сохранена.");
    await run(async () => {
        await loadTasks();
        if (taskId) restoreTaskFocus(taskId, ".edit-task");
    });
}, message => {
    element("dialog-error").textContent = message;
});
onSubmit("dates", loadStatistics);
onSubmit("password-form", async data => {
    await request("/auth/change-password", "POST", data, tokens?.access_token)
        .catch(async error => {
            if (error.status !== 401 || error.message !== "Войдите в аккаунт") {
                throw error;
            }
            await api("/auth/change-password", "POST", data);
        });
    showAuth();
    notify("Пароль изменён. Войдите с новым паролем.");
});
bindClick("logout", async () => {
    await withSessionLock(() => request("/auth/session", "DELETE"));
    showAuth();
    notify("Вы вышли из аккаунта.");
});
bindClick("backup", async () => {
    const receipt = await api("/backups", "POST");
    element("download-form").elements.id.value = receipt.id;
    notify("Копия сохранена. Задач: " + receipt.task_count + ".");
});
onSubmit("download-form", async data => {
    const id = data.id.trim();
    const backup = await api("/backups/" + encodeURIComponent(id));
    const blob = new Blob([JSON.stringify(backup, null, 2)], {type: "application/json"});
    download(blob, "todo-" + id + ".json");
});
bindClick("export", async () => download(await api("/tasks/export.csv"), "tasks.csv"));

function download(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function updateReminderButton() {
    element("add-reminder").disabled = element("intervals").childElementCount >= 8;
}

function addReminder(minutes) {
    const row = text("div", "", "actions");
    const amount = document.createElement("input");
    const unit = document.createElement("select");
    amount.type = "number";
    amount.required = true;
    amount.min = 1;
    amount.setAttribute("aria-label", "За сколько напомнить");
    unit.setAttribute("aria-label", "Единица времени");
    unit.add(new Option("минут", "1"));
    unit.add(new Option("часов", "60"));
    unit.value = minutes % 60 ? "1" : "60";
    amount.value = minutes / Number(unit.value);
    const setLimit = () => { amount.max = 1440 / Number(unit.value); };
    unit.addEventListener("change", setLimit);
    setLimit();
    row.append(amount, unit, button("Убрать", () => {
        row.remove();
        updateReminderButton();
        element("add-reminder").focus();
    }));
    element("intervals").append(row);
    updateReminderButton();
    return amount;
}

element("add-reminder").addEventListener("click", () => addReminder(60).focus());

let reminderTimer;
let reminderRequest = 0;
async function loadReminders() {
    if (!tokens || document.hidden) return;
    const serial = ++reminderRequest;
    let alerts;
    try {
        alerts = await api("/tasks/reminders");
    } catch {
        return;
    }
    if (serial !== reminderRequest) return;
    const list = element("reminders");
    const rows = [];
    for (const alert of alerts) {
        const key = [alert.id, alert.deadline, alert.minutes].join("/");
        if (sessionStorage.getItem(key)) continue;
        const row = text("div", "", "actions");
        row.dataset.key = key;
        const when = alert.deadline.slice(11, 16);
        const interval = alert.minutes % 60 ? alert.minutes + " мин" : alert.minutes / 60 + " ч";
        const label = "Напоминание за " + interval + " · " + alert.title + " · до " + when;
        row.append(text("strong", label), button("Скрыть", () => {
            sessionStorage.setItem(key, "1");
            row.remove();
        }));
        rows.push(row);
    }
    if (rows.length !== list.childElementCount ||
        rows.some((row, i) => !row.isEqualNode(list.children[i]))) {
        list.replaceChildren(...rows);
    }
}
document.addEventListener("visibilitychange", loadReminders);

void restoreAccount();
