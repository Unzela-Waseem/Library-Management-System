document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('chatForm');
  var input = document.getElementById('chatInput');
  var messages = document.getElementById('chatMessages');
  var typingRow = document.getElementById('typingRow');
  var confirmBox = document.getElementById('confirmBox');
  var confirmText = document.getElementById('confirmText');
  var btnYes = document.getElementById('confirmYes');
  var btnNo = document.getElementById('confirmNo');
  if (!form || !input || !messages) return;

  function scrollDown() { messages.scrollTop = messages.scrollHeight; }
  function addMessage(text, isUser) {
    var row = document.createElement('div');
    row.className = 'msg ' + (isUser ? 'msg-user' : 'msg-bot');
    var bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.textContent = text;
    row.appendChild(bubble);
    messages.appendChild(row);
    scrollDown();
    return row;
  }
  function showTyping(v) { typingRow.classList.toggle('hidden', !v); if (v) scrollDown(); }
  function handleConfirmation(conf, replyText) {
    if (conf) {
      confirmText.textContent = 'Confirm reservation for "' + conf.book_title + '"?';
      confirmBox.classList.remove('hidden');
    } else {
      confirmBox.classList.add('hidden');
    }
  }
  async function sendChat(message) {
    showTyping(true);
    try {
      var res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: message })
      });
      var data = await res.json();
      showTyping(false);
      if (!res.ok) { addMessage(data.error || 'Something went wrong. Please try again.', false); return; }
      addMessage(data.reply || 'No reply.', false);
      handleConfirmation(data.confirmation, data.reply);
    } catch (e) {
      showTyping(false);
      addMessage('Network error. Please check your connection and try again.', false);
    }
  }
  async function sendConfirm(yes) {
    confirmBox.classList.add('hidden');
    showTyping(true);
    try {
      var res = await fetch('/api/chat/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm: yes })
      });
      var data = await res.json();
      showTyping(false);
      addMessage(data.reply || 'Done.', false);
    } catch (e) {
      showTyping(false);
      addMessage('Could not complete that action. Please try again.', false);
    }
  }
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    addMessage(text, true);
    input.value = '';
    sendChat(text);
  });
  btnYes.addEventListener('click', function () { sendConfirm(true); });
  btnNo.addEventListener('click', function () { sendConfirm(false); });
  input.focus();
});
