/**
 * LectureMate — Логика фронтенда.
 * 
 * Управление загрузкой файлов, WebSocket-прогрессом, историей и настройками.
 */

// === Состояние приложения ===
const state = {
    selectedFile: null,
    currentTaskId: null,
    ws: null,
};

// === DOM-элементы ===
const $ = (id) => document.getElementById(id);

const dom = {
    // Навигация
    statusDot: $('status-dot'),
    statusText: $('status-text'),

    // Загрузка
    uploadZone: $('upload-zone'),
    fileInput: $('file-input'),
    btnBrowse: $('btn-browse'),
    selectedFile: $('selected-file'),
    fileName: $('file-name'),
    fileSize: $('file-size'),
    btnRemoveFile: $('btn-remove-file'),
    subject: $('subject'),
    customTitle: $('custom-title'),
    customFolder: $('custom-folder'),
    btnProcess: $('btn-process'),

    // Прогресс
    processing: $('processing'),
    processingFile: $('processing-file'),
    progressFill: $('progress-fill'),
    progressPercent: $('progress-percent'),
    processingMessage: $('processing-message'),

    // Стадии
    stageTranscribing: $('stage-transcribing'),
    stageSummarizing: $('stage-summarizing'),
    stageSaving: $('stage-saving'),

    // Результат
    result: $('result'),
    resultTitle: $('result-title'),
    resultObsidianPath: $('result-obsidian-path'),
    resultDuration: $('result-duration'),
    resultSummary: $('result-summary'),
    resultTranscript: $('result-transcript'),
    resultSummaryContent: $('result-summary-content'),
    resultTranscriptContent: $('result-transcript-content'),
    btnNewUpload: $('btn-new-upload'),

    // История
    historyList: $('history-list'),
    historyEmpty: $('history-empty'),

    // Настройки
    healthWhisper: $('health-whisper'),
    healthOllama: $('health-ollama'),
    healthObsidian: $('health-obsidian'),
    settingWhisperModel: $('setting-whisper-model'),
    settingOllamaModel: $('setting-ollama-model'),
    settingObsidianFolder: $('setting-obsidian-folder'),
    btnRefreshHealth: $('btn-refresh-health'),
};


// === Инициализация ===
document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initUpload();
    initResultTabs();
    checkHealth();
    loadSettings();
    loadHistory();
    loadObsidianFolders();
});


// === Навигация (табы) ===
function initTabs() {
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            switchTab(tab.dataset.tab);
        });
    });
}

function switchTab(tabName) {
    // Обновляем активный таб в навигации
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
    document.querySelector(`.nav-tab[data-tab="${tabName}"]`).classList.add('active');

    // Показываем нужный контент
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    $(`content-${tabName}`).classList.add('active');

    // Обновляем данные при переходе
    if (tabName === 'history') loadHistory();
    if (tabName === 'settings') { checkHealth(); loadSettings(); }
}

// Делаем функцию глобальной для onclick в HTML
window.switchTab = switchTab;


// === Загрузка файлов ===
function initUpload() {
    const zone = dom.uploadZone;

    // Drag & Drop
    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('dragover');
    });

    zone.addEventListener('dragleave', () => {
        zone.classList.remove('dragover');
    });

    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file) selectFile(file);
    });

    // Клик по зоне
    zone.addEventListener('click', () => dom.fileInput.click());
    dom.btnBrowse.addEventListener('click', (e) => {
        e.stopPropagation();
        dom.fileInput.click();
    });

    // Выбор файла через input
    dom.fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) selectFile(file);
    });

    // Удаление файла
    dom.btnRemoveFile.addEventListener('click', clearFile);

    // Кнопка обработки
    dom.btnProcess.addEventListener('click', processFile);

    // Новая загрузка
    dom.btnNewUpload.addEventListener('click', resetUpload);

    // Обновление здоровья
    dom.btnRefreshHealth.addEventListener('click', checkHealth);
}

function selectFile(file) {
    state.selectedFile = file;
    dom.fileName.textContent = file.name;
    dom.fileSize.textContent = formatSize(file.size);
    dom.selectedFile.classList.remove('hidden');
    dom.uploadZone.style.display = 'none';
}

function clearFile() {
    state.selectedFile = null;
    dom.fileInput.value = '';
    dom.selectedFile.classList.add('hidden');
    dom.uploadZone.style.display = '';
}

function resetUpload() {
    clearFile();
    dom.processing.classList.add('hidden');
    dom.result.classList.add('hidden');
    dom.uploadZone.style.display = '';

    // Сброс стадий
    resetStages();
    dom.progressFill.style.width = '0%';
    dom.progressPercent.textContent = '0%';
}


// === Обработка файла ===
async function processFile() {
    if (!state.selectedFile) return;

    const formData = new FormData();
    formData.append('file', state.selectedFile);
    formData.append('subject', dom.subject.value.trim());
    formData.append('custom_title', dom.customTitle.value.trim());
    formData.append('custom_folder', dom.customFolder.value.trim());

    // Показываем прогресс
    dom.selectedFile.classList.add('hidden');
    dom.processing.classList.remove('hidden');
    dom.processingFile.textContent = state.selectedFile.name;
    resetStages();

    try {
        const response = await fetch('/api/upload', {
            method: 'POST',
            body: formData,
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Ошибка загрузки');
        }

        const data = await response.json();
        state.currentTaskId = data.task_id;

        // Подключаемся к WebSocket для прогресса
        connectWebSocket(data.task_id);

        // Также запускаем polling как fallback
        startPolling(data.task_id);

    } catch (error) {
        showError(error.message);
    }
}


// === WebSocket прогресс ===
function connectWebSocket(taskId) {
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${location.host}/api/ws/progress/${taskId}`;

    try {
        state.ws = new WebSocket(wsUrl);

        state.ws.onmessage = (event) => {
            const status = JSON.parse(event.data);
            updateProgress(status);
        };

        state.ws.onerror = () => {
            console.log('WebSocket недоступен, используем polling');
        };

        state.ws.onclose = () => {
            state.ws = null;
        };
    } catch (e) {
        console.log('WebSocket не поддерживается, используем polling');
    }
}

// === Polling (fallback) ===
function startPolling(taskId) {
    const pollInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/status/${taskId}`);
            if (response.ok) {
                const status = await response.json();
                updateProgress(status);

                // Останавливаем при завершении
                if (status.stage === 'done' || status.stage === 'error') {
                    clearInterval(pollInterval);
                }
            }
        } catch (e) {
            // Игнорируем ошибки polling
        }
    }, 2000);

    // Очистка при уходе со страницы
    window.addEventListener('beforeunload', () => clearInterval(pollInterval));
}

// === Обновление прогресса ===
function updateProgress(status) {
    // Обновляем прогресс-бар
    dom.progressFill.style.width = `${status.progress}%`;
    dom.progressPercent.textContent = `${Math.round(status.progress)}%`;
    dom.processingMessage.textContent = status.message;

    // Обновляем стадии
    const stageMap = {
        'transcribing': dom.stageTranscribing,
        'summarizing': dom.stageSummarizing,
        'saving': dom.stageSaving,
    };

    const stageOrder = ['transcribing', 'summarizing', 'saving'];
    const currentIndex = stageOrder.indexOf(status.stage);

    stageOrder.forEach((stageName, index) => {
        const el = stageMap[stageName];
        el.classList.remove('active', 'done', 'error');
        const statusEl = el.querySelector('.stage-status');
        const percentEl = el.querySelector('.stage-percent');
        const fillEl = el.querySelector('.stage-progress-fill');

        if (status.stage === 'error') {
            if (index === currentIndex) {
                el.classList.add('error');
                statusEl.textContent = '❌';
            }
        } else if (index < currentIndex || status.stage === 'done') {
            el.classList.add('done');
            statusEl.textContent = '✅';
            if (percentEl) percentEl.textContent = '100%';
            if (fillEl) fillEl.style.width = '100%';
        } else if (index === currentIndex) {
            el.classList.add('active');
            statusEl.textContent = '⏳';
            if (status.stage_progress !== undefined && status.stage_progress !== null) {
                const rounded = Math.round(status.stage_progress);
                if (percentEl) percentEl.textContent = `${rounded}%`;
                if (fillEl) fillEl.style.width = `${status.stage_progress}%`;
            }
        } else {
            if (percentEl) percentEl.textContent = '';
            if (fillEl) fillEl.style.width = '0%';
        }
    });

    // При завершении — показываем результат
    if (status.stage === 'done') {
        loadResult(status.task_id);
    }

    // При ошибке
    if (status.stage === 'error') {
        showError(status.message);
    }
}

function resetStages() {
    ['stage-transcribing', 'stage-summarizing', 'stage-saving'].forEach(id => {
        const el = $(id);
        el.classList.remove('active', 'done', 'error');
        el.querySelector('.stage-status').textContent = '⏳';
    });
}


// === Результат ===
async function loadResult(taskId) {
    try {
        const response = await fetch(`/api/result/${taskId}`);
        if (!response.ok) throw new Error('Не удалось загрузить результат');

        const result = await response.json();

        dom.resultTitle.textContent = result.summary.title;
        dom.resultObsidianPath.textContent = result.obsidian_path || 'Не сохранено';
        dom.resultDuration.textContent = formatDuration(result.transcript.duration);
        dom.resultSummary.textContent = result.summary.summary;
        dom.resultTranscript.textContent = result.transcript.text;

        // Показываем результат
        dom.processing.classList.add('hidden');
        dom.result.classList.remove('hidden');

        // Обновляем историю
        loadHistory();

    } catch (error) {
        console.error('Ошибка загрузки результата:', error);
    }
}


// === Табы результата ===
function initResultTabs() {
    document.querySelectorAll('.result-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.result-tab').forEach(t => t.classList.remove('active'));
            tab.classList.add('active');

            const target = tab.dataset.result;
            dom.resultSummaryContent.classList.toggle('hidden', target !== 'summary');
            dom.resultTranscriptContent.classList.toggle('hidden', target !== 'transcript');
        });
    });
}


// === История ===
async function loadHistory() {
    try {
        const response = await fetch('/api/history');
        if (!response.ok) return;

        const history = await response.json();

        if (history.length === 0) {
            dom.historyEmpty.classList.remove('hidden');
            return;
        }

        dom.historyEmpty.classList.add('hidden');

        // Удаляем старые элементы (кроме empty-state)
        dom.historyList.querySelectorAll('.history-item').forEach(el => el.remove());

        // Добавляем элементы
        history.forEach(record => {
            const item = document.createElement('div');
            item.className = 'history-item';
            item.innerHTML = `
                <span class="history-icon">📝</span>
                <div class="history-info">
                    <div class="history-title">${escapeHtml(record.title)}</div>
                    <div class="history-meta">
                        <span>📂 ${escapeHtml(record.subject || 'Без предмета')}</span>
                        <span>⏱️ ${formatDuration(record.duration)}</span>
                        <span>📅 ${formatDate(record.created_at)}</span>
                    </div>
                </div>
                <div class="history-actions">
                    <span class="history-arrow">→</span>
                    <button class="btn-history-delete" title="Удалить из истории" data-id="${record.task_id}">🗑️</button>
                </div>
            `;

            item.addEventListener('click', (e) => {
                // Если клик был по кнопке удаления, не открываем запись
                if (e.target.closest('.btn-history-delete')) {
                    deleteHistoryRecord(record.task_id);
                    return;
                }

                // Переходим к результату
                switchTab('upload');
                loadResult(record.task_id);
            });

            dom.historyList.insertBefore(item, dom.historyEmpty);
        });

    } catch (error) {
        console.error('Ошибка загрузки истории:', error);
    }
}

async function deleteHistoryRecord(taskId) {
    if (!confirm('Вы уверены, что хотите удалить эту запись из истории? Заметка в Obsidian останется.')) return;

    try {
        const response = await fetch(`/api/history/${taskId}`, {
            method: 'DELETE'
        });

        if (response.ok) {
            // Перезагружаем историю
            loadHistory();
        } else {
            console.error('Ошибка удаления записи:', await response.text());
            alert('Не удалось удалить запись. Попробуйте обновить страницу.');
        }
    } catch (error) {
        console.error('Ошибка сети при удалении:', error);
    }
}


// === Здоровье сервисов ===
async function checkHealth() {
    try {
        const response = await fetch('/api/health');
        if (!response.ok) throw new Error();

        const health = await response.json();

        updateHealthBadge(dom.healthWhisper, health.whisper, health.whisper_model);
        updateHealthBadge(dom.healthOllama, health.ollama, health.ollama_model);
        updateHealthBadge(dom.healthObsidian, health.obsidian);

        // Обновляем статус в навигации
        const allOnline = health.whisper && health.ollama && health.obsidian;
        const someOnline = health.whisper || health.ollama || health.obsidian;

        dom.statusDot.className = 'status-dot ' + (allOnline ? 'online' : someOnline ? 'partial' : 'offline');
        dom.statusText.textContent = allOnline ? 'Все сервисы онлайн' : someOnline ? 'Частично доступен' : 'Офлайн';

    } catch (error) {
        dom.statusDot.className = 'status-dot offline';
        dom.statusText.textContent = 'Ошибка подключения';
    }
}

function updateHealthBadge(element, isOnline, model = '') {
    element.className = 'health-badge ' + (isOnline ? 'online' : 'offline');
    element.textContent = isOnline ? (model || 'онлайн') : 'офлайн';
}


// === Настройки ===
async function loadSettings() {
    try {
        const response = await fetch('/api/settings');
        if (!response.ok) return;

        const settings = await response.json();
        dom.settingWhisperModel.textContent = settings.whisper_model;
        dom.settingOllamaModel.textContent = settings.ollama_model;
        dom.settingObsidianFolder.textContent = settings.obsidian_vault_folder;

    } catch (error) {
        console.error('Ошибка загрузки настроек:', error);
    }
}

async function loadObsidianFolders() {
    try {
        const response = await fetch('/api/obsidian/folders');
        if (!response.ok) return;

        const data = await response.json();

        // Очищаем select
        dom.customFolder.innerHTML = '';

        // Добавляем дефолтную опцию (из .env)
        const defaultOption = document.createElement('option');
        defaultOption.value = '';
        defaultOption.textContent = 'По умолчанию (из настроек)';
        dom.customFolder.appendChild(defaultOption);

        // Добавляем папки из Obsidian
        data.folders.forEach(folder => {
            const option = document.createElement('option');
            option.value = folder === '/' ? '' : folder;
            option.textContent = folder === '/' ? 'Корневая папка (Vault)' : `📁 ${folder}`;
            dom.customFolder.appendChild(option);
        });

    } catch (error) {
        console.error('Ошибка загрузки папок:', error);
        dom.customFolder.innerHTML = '<option value="">Ошибка загрузки папок</option>';
    }
}


// === Ошибки ===
function showError(message) {
    dom.processingMessage.textContent = `❌ ${message}`;
    dom.processingMessage.style.color = 'var(--error)';
}


// === Утилиты ===
function formatSize(bytes) {
    if (bytes < 1024) return bytes + ' Б';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' КБ';
    return (bytes / (1024 * 1024)).toFixed(1) + ' МБ';
}

function formatDuration(seconds) {
    if (!seconds) return '—';
    const min = Math.floor(seconds / 60);
    const sec = Math.floor(seconds % 60);
    return `${min}:${sec.toString().padStart(2, '0')}`;
}

function formatDate(dateStr) {
    if (!dateStr) return '—';
    const date = new Date(dateStr);
    return date.toLocaleDateString('ru-RU', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
    });
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
