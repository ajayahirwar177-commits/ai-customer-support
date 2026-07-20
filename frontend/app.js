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

// Authentication
function switchAuthTab(mode) {
    authMode = mode;
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    event.target.classList.add('active');
    document.getElementById('auth-submit-btn').textContent = mode === 'login' ? 'Login' : 'Register';
    authError.textContent = '';
}

async function handleAuth(e) {
    e.preventDefault();
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    
    try {
        if (authMode === 'register') {
            const res = await fetch(`${API_BASE}/auth/register`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({email, password})
            });
            if (!res.ok) throw new Error(await res.text());
            switchAuthTab('login');
            authError.textContent = 'Registration successful! Please login.';
            authError.style.color = 'var(--success-color)';
            return;
        }

        // Login
        const formData = new URLSearchParams();
        formData.append('username', email);
        formData.append('password', password);
        
        const res = await fetch(`${API_BASE}/auth/token`, {
            method: 'POST',
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: formData
        });
        
        if (!res.ok) throw new Error('Invalid credentials');
        
        const data = await res.json();
        currentToken = data.access_token;
        localStorage.setItem('token', currentToken);
        userDisplay.textContent = email;
        showApp();
    } catch (err) {
        authError.style.color = 'var(--error-color)';
        authError.textContent = err.message;
    }
}

async function verifyToken() {
    try {
        const res = await fetch(`${API_BASE}/auth/me`, {
            headers: {'Authorization': `Bearer ${currentToken}`}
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

// Documents
async function uploadDocument(e) {
    const file = e.target.files[0];
    if (!file) return;
    
    const formData = new FormData();
    formData.append('file', file);
    
    uploadStatus.textContent = 'Uploading...';
    uploadStatus.style.color = 'var(--text-secondary)';
    
    try {
        const res = await fetch(`${API_BASE}/documents/`, {
            method: 'POST',
            headers: {'Authorization': `Bearer ${currentToken}`},
            body: formData
        });
        
        if (!res.ok) throw new Error('Upload failed');
        uploadStatus.textContent = 'Document uploaded successfully!';
        uploadStatus.style.color = 'var(--success-color)';
        setTimeout(() => uploadStatus.textContent = '', 3000);
    } catch (err) {
        uploadStatus.textContent = err.message;
        uploadStatus.style.color = 'var(--error-color)';
    }
    e.target.value = '';
}

// Conversations
async function loadConversations() {
    try {
        const res = await fetch(`${API_BASE}/chat/conversations`, {
            headers: {'Authorization': `Bearer ${currentToken}`}
        });
        const convos = await res.json();
        
        conversationList.innerHTML = '';
        convos.forEach(c => {
            const li = document.createElement('li');
            li.className = `conv-item ${c.id === currentConversationId ? 'active' : ''}`;
            li.textContent = c.title || 'New Conversation';
            li.onclick = () => selectConversation(c.id);
            conversationList.appendChild(li);
        });
    } catch(e) {
        console.error(e);
    }
}

async function createNewConversation() {
    try {
        const res = await fetch(`${API_BASE}/chat/conversations`, {
            method: 'POST',
            headers: {'Authorization': `Bearer ${currentToken}`}
        });
        const c = await res.json();
        await selectConversation(c.id);
        loadConversations();
    } catch(e) {
        console.error(e);
    }
}

async function selectConversation(id) {
    currentConversationId = id;
    loadConversations();
    chatMessages.innerHTML = '';
    
    try {
        const res = await fetch(`${API_BASE}/chat/conversations/${id}`, {
            headers: {'Authorization': `Bearer ${currentToken}`}
        });
        const convo = await res.json();
        document.getElementById('current-chat-title').textContent = convo.title || 'Conversation';
        
        convo.messages.forEach(msg => {
            appendMessage(msg.role, msg.content);
        });
        scrollToBottom();
    } catch(e) {
        console.error(e);
    }
}

function appendMessage(role, text) {
    const div = document.createElement('div');
    div.className = `message ${role === 'user' ? 'user-msg' : 'ai-msg'}`;
    
    const avatar = document.createElement('div');
    avatar.className = 'avatar';
    avatar.textContent = role === 'user' ? 'U' : 'AI';
    
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    
    // Simple markdown formatting (bold, newlines)
    let formattedText = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    formattedText = formattedText.replace(/\n/g, '<br>');
    bubble.innerHTML = formattedText;
    
    div.appendChild(avatar);
    div.appendChild(bubble);
    chatMessages.appendChild(div);
    scrollToBottom();
    return bubble; // Return for streaming updates
}

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Chat Streaming
async function sendMessage(e) {
    e.preventDefault();
    const text = chatInput.value.trim();
    if (!text || !currentConversationId) return;
    
    appendMessage('user', text);
    chatInput.value = '';
    chatInput.style.height = 'auto';
    sendBtn.disabled = true;
    
    // Add typing indicator
    const aiBubble = appendMessage('ai', '<div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>');
    
    try {
        const res = await fetch(`${API_BASE}/chat/conversations/${currentConversationId}/messages`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${currentToken}`
            },
            body: JSON.stringify({message: text})
        });
        
        if (!res.ok) throw new Error('Chat failed');
        
        aiBubble.innerHTML = '';
        let fullResponse = '';
        
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        
        while(true) {
            const {done, value} = await reader.read();
            if (done) break;
            
            const chunk = decoder.decode(value, {stream: true});
            // SSE chunks look like "data: hello\n\n"
            const lines = chunk.split('\n');
            
            for(let line of lines) {
                if (line.startsWith('data: ')) {
                    const data = line.substring(6);
                    if (data === '[DONE]') break;
                    fullResponse += data;
                    aiBubble.innerHTML = fullResponse.replace(/\n/g, '<br>').replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
                    scrollToBottom();
                }
            }
        }
        
        // Refresh convo list in case title updated
        loadConversations();
    } catch(err) {
        aiBubble.innerHTML = `<span style="color:var(--error-color)">Error: ${err.message}</span>`;
    }
}
