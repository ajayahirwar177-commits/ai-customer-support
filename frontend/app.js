const API_BASE = window.location.origin;

let currentToken = localStorage.getItem('token');
let currentConversationId = null;

// UI Elements
const authOverlay = document.getElementById('auth-overlay');
const appContainer = document.getElementById('app-container');
const userDisplay = document.getElementById('user-display');
const conversationList = document.getElementById('conversation-list');
const chatMessages = document.getElementById('chat-messages');
const chatInput = document.getElementById('chat-input');
const sendBtn = document.getElementById('send-btn');
const authError = document.getElementById('auth-error');
const uploadStatus = document.getElementById('upload-status');

let authMode = 'login'; // login or register

// Initialize
if (currentToken) {
    verifyToken();
} else {
    showAuth();
}

function showAuth() {
    authOverlay.classList.remove('hidden');
    appContainer.classList.add('hidden');
}

function showApp() {
    authOverlay.classList.add('hidden');
    appContainer.classList.remove('hidden');
    loadConversations();
}

// Auto-resize textarea
function autoResize(textarea) {
    textarea.style.height = 'auto';
    textarea.style.height = (textarea.scrollHeight) + 'px';
    sendBtn.disabled = textarea.value.trim().length === 0;
}

function handleEnter(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        if (!sendBtn.disabled) {
            sendMessage(e);
        }
    }
}

// ── Authentication ───────────────────────────────────────────────────────────

function switchAuthTab(mode) {
    authMode = mode;
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    event.target.classList.add('active');
    document.getElementById('auth-submit-btn').textContent = mode === 'login' ? 'Login' : 'Register';
    authError.textContent = '';
    authError.style.color = 'var(--error-color)';
}

async function handleAuth(e) {
    e.preventDefault();
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    const btn = document.getElementById('auth-submit-btn');

    btn.disabled = true;
    btn.textContent = authMode === 'login' ? 'Logging in...' : 'Registering...';
    authError.textContent = '';

    try {
        if (authMode === 'register') {
            // POST /auth/signup  (backend endpoint)
            const res = await fetch(`${API_BASE}/auth/signup`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email, password })
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({ detail: 'Registration failed' }));
                throw new Error(err.detail || 'Registration failed');
            }

            // Auto-login after register — signup already returns tokens
            const data = await res.json();
            currentToken = data.access_token;
            localStorage.setItem('token', currentToken);
            userDisplay.textContent = email;
            showApp();
            return;
        }

        // POST /auth/login  with JSON body (backend uses LoginRequest schema)
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Invalid credentials' }));
            throw new Error(err.detail || 'Invalid credentials');
        }

        const data = await res.json();
        currentToken = data.access_token;
        localStorage.setItem('token', currentToken);
        userDisplay.textContent = email;
        showApp();

    } catch (err) {
        authError.style.color = 'var(--error-color)';
        authError.textContent = err.message;
    } finally {
        btn.disabled = false;
        btn.textContent = authMode === 'login' ? 'Login' : 'Register';
    }
}

async function verifyToken() {
    try {
        const res = await fetch(`${API_BASE}/auth/me`, {
            headers: { 'Authorization': `Bearer ${currentToken}` }
        });
        if (!res.ok) throw new Error('Token expired');
        const user = await res.json();
        userDisplay.textContent = user.email;
        showApp();
    } catch (e) {
        logout();
    }
}

function logout() {
    currentToken = null;
    localStorage.removeItem('token');
    showAuth();
}

// ── Documents ────────────────────────────────────────────────────────────────

async function uploadDocument(e) {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    uploadStatus.textContent = 'Uploading...';
    uploadStatus.style.color = 'var(--text-secondary)';

    try {
        // POST /documents/upload  (backend endpoint)
        const res = await fetch(`${API_BASE}/documents/upload`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${currentToken}` },
            body: formData
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Upload failed' }));
            throw new Error(err.detail || 'Upload failed');
        }
        uploadStatus.textContent = '✓ Document uploaded! Processing in background...';
        uploadStatus.style.color = 'var(--success-color)';
        setTimeout(() => { uploadStatus.textContent = ''; }, 5000);
    } catch (err) {
        uploadStatus.textContent = '✗ ' + err.message;
        uploadStatus.style.color = 'var(--error-color)';
    }
    e.target.value = '';
}

// ── Conversations ────────────────────────────────────────────────────────────

async function loadConversations() {
    try {
        const res = await fetch(`${API_BASE}/chat/conversations`, {
            headers: { 'Authorization': `Bearer ${currentToken}` }
        });
        if (!res.ok) return;
        const convos = await res.json();

        conversationList.innerHTML = '';
        convos.forEach(c => {
            const li = document.createElement('li');
            li.className = `conv-item ${c.id === currentConversationId ? 'active' : ''}`;
            li.textContent = c.title || 'New Conversation';
            li.onclick = () => selectConversation(c.id);
            conversationList.appendChild(li);
        });
    } catch (e) {
        console.error('loadConversations:', e);
    }
}

async function createNewConversation() {
    try {
        const res = await fetch(`${API_BASE}/chat/conversations`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${currentToken}`,
                'Content-Type': 'application/json'
            }
        });
        if (!res.ok) throw new Error('Failed to create conversation');
        const c = await res.json();
        currentConversationId = c.id;
        chatMessages.innerHTML = '';
        document.getElementById('current-chat-title').textContent = 'New Conversation';
        await loadConversations();
    } catch (e) {
        console.error('createNewConversation:', e);
    }
}

async function selectConversation(id) {
    currentConversationId = id;
    chatMessages.innerHTML = '';

    try {
        const res = await fetch(`${API_BASE}/chat/conversations/${id}`, {
            headers: { 'Authorization': `Bearer ${currentToken}` }
        });
        if (!res.ok) throw new Error('Not found');
        const convo = await res.json();
        document.getElementById('current-chat-title').textContent = convo.title || 'Conversation';

        (convo.messages || []).forEach(msg => {
            appendMessage(msg.role === 'assistant' ? 'ai' : msg.role, msg.content);
        });
        scrollToBottom();
        loadConversations(); // highlight active
    } catch (e) {
        console.error('selectConversation:', e);
    }
}

// ── Chat Message Helpers ─────────────────────────────────────────────────────

function renderMarkdown(text) {
    return text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>')
        .replace(/\n/g, '<br>');
}

function appendMessage(role, text) {
    const div = document.createElement('div');
    div.className = `message ${role === 'user' ? 'user-msg' : 'ai-msg'}`;

    const avatar = document.createElement('div');
    avatar.className = 'avatar';
    avatar.textContent = role === 'user' ? 'U' : 'AI';

    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.innerHTML = renderMarkdown(text);

    div.appendChild(avatar);
    div.appendChild(bubble);
    chatMessages.appendChild(div);
    scrollToBottom();
    return bubble; // returned so streaming can update it
}

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// ── Chat Streaming ───────────────────────────────────────────────────────────

async function sendMessage(e) {
    e.preventDefault();
    const text = chatInput.value.trim();
    if (!text) return;

    // If no conversation is selected, create one first
    if (!currentConversationId) {
        await createNewConversation();
        if (!currentConversationId) {
            alert('Please create a conversation first by clicking the + button.');
            return;
        }
    }

    appendMessage('user', text);
    chatInput.value = '';
    chatInput.style.height = 'auto';
    sendBtn.disabled = true;

    // Typing indicator
    const aiBubble = appendMessage('ai', '<div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>');
    aiBubble.innerHTML = '<div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>';

    let fullResponse = '';
    let hasCitations = false;

    try {
        const res = await fetch(`${API_BASE}/chat/conversations/${currentConversationId}/messages`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${currentToken}`
            },
            body: JSON.stringify({ message: text })
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Chat request failed' }));
            throw new Error(err.detail || 'Chat request failed');
        }

        aiBubble.innerHTML = '';

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });

            // Process complete SSE lines
            const lines = buffer.split('\n');
            buffer = lines.pop(); // keep incomplete line in buffer

            for (const line of lines) {
                if (!line.startsWith('data: ')) continue;
                const raw = line.substring(6).trim();
                if (!raw) continue;

                // Try JSON SSE format: {"type":"token","content":"..."}
                try {
                    const parsed = JSON.parse(raw);
                    if (parsed.type === 'token') {
                        fullResponse += parsed.content;
                        aiBubble.innerHTML = renderMarkdown(fullResponse);
                        scrollToBottom();
                    } else if (parsed.type === 'citations' && parsed.citations?.length > 0) {
                        hasCitations = true;
                        // Append citation list below the answer
                        const citDiv = document.createElement('div');
                        citDiv.style.cssText = 'margin-top:0.75rem;font-size:0.8rem;color:var(--text-secondary);border-top:1px solid var(--border-color);padding-top:0.5rem;';
                        citDiv.innerHTML = '<strong>Sources:</strong> ' +
                            parsed.citations.map(c => `<span style="margin-right:0.5rem">📄 ${c.source || c}</span>`).join('');
                        aiBubble.appendChild(citDiv);
                    } else if (parsed.type === 'done') {
                        break;
                    } else if (parsed.type === 'error') {
                        throw new Error(parsed.message);
                    }
                } catch (jsonErr) {
                    // Fallback: treat raw data as plain text token
                    if (raw !== '[DONE]') {
                        fullResponse += raw;
                        aiBubble.innerHTML = renderMarkdown(fullResponse);
                        scrollToBottom();
                    }
                }
            }
        }

        loadConversations(); // refresh sidebar title

    } catch (err) {
        aiBubble.innerHTML = `<span style="color:var(--error-color)">⚠ Error: ${err.message}</span>`;
    } finally {
        sendBtn.disabled = chatInput.value.trim().length === 0;
    }
}
