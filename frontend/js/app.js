const tokenKey = 'blogEditorialToken';
let currentArticleId = null;
let draftId = null;

const $ = (selector) => document.querySelector(selector);
const authHeaders = (extra = {}) => ({...extra, ...(localStorage.getItem(tokenKey) ? {Authorization: `Bearer ${localStorage.getItem(tokenKey)}`} : {})});

function escapeHtml(value = '') {
  return value.replace(/[&<>'"]/g, (character) => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[character]));
}

function markdownToHtml(markdown = '') {
  return escapeHtml(markdown).split('\n').map(line => {
    if (line.startsWith('# ')) return `<h2>${line.slice(2)}</h2>`;
    if (line.startsWith('## ')) return `<h3>${line.slice(3)}</h3>`;
    if (!line.trim()) return '';
    return `<p>${line}</p>`;
  }).join('');
}

function showView(name) {
  ['public','editor','moderation'].forEach(view => $(`#${view}View`).classList.toggle('hidden', view !== name));
  if (name === 'moderation') loadComments();
}

document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));

async function loadArticles() {
  const response = await fetch('/api/articles?status=published');
  const articles = await response.json();
  $('#articleGrid').innerHTML = articles.map(article => `
    <article class="card">
      <p class="eyebrow">${escapeHtml(article.theme)}</p>
      <h2>${escapeHtml(article.title)}</h2>
      <p>${escapeHtml(article.summary)}</p>
      <button data-article="${article.id}">Leer artículo</button>
    </article>`).join('');
  document.querySelectorAll('[data-article]').forEach(button => button.addEventListener('click', () => loadArticle(button.dataset.article)));
}

async function loadArticle(id) {
  currentArticleId = id;
  const [articleResponse, commentsResponse] = await Promise.all([fetch(`/api/articles/${id}`), fetch(`/api/articles/${id}/comments`)]);
  const article = await articleResponse.json();
  const comments = await commentsResponse.json();
  $('#articleGrid').classList.add('hidden');
  $('#articleDetail').classList.remove('hidden');
  $('#articleDetail').innerHTML = `
    <button id="backToArticles">← Todos los artículos</button>
    <p class="eyebrow">${escapeHtml(article.theme)}</p>
    <h1>${escapeHtml(article.title)}</h1>
    <div class="content">${markdownToHtml(article.content)}</div>
    <section class="comment-box">
      <h2>Comentarios</h2>
      <div id="publicComments">${comments.map(comment => `<p><strong>${escapeHtml(comment.display_name)}</strong><br>${escapeHtml(comment.body)}</p>`).join('') || '<p>Aún no hay comentarios publicados.</p>'}</div>
      <form id="commentForm">
        <input id="commentName" maxlength="50" placeholder="Nombre público (opcional)">
        <textarea id="commentBody" required maxlength="2000" rows="5" placeholder="Participa con respeto"></textarea>
        <button class="primary" type="submit">Enviar comentario</button>
        <p id="commentStatus" class="status"></p>
      </form>
    </section>`;
  $('#backToArticles').addEventListener('click', () => {$('#articleDetail').classList.add('hidden'); $('#articleGrid').classList.remove('hidden');});
  $('#commentForm').addEventListener('submit', submitComment);
}

async function submitComment(event) {
  event.preventDefault();
  const response = await fetch('/api/comments', {
    method: 'POST', headers: authHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({article_id:Number(currentArticleId), display_name:$('#commentName').value || 'Anónimo', body:$('#commentBody').value})
  });
  const result = await response.json();
  $('#commentStatus').textContent = response.ok ? (result.status === 'approved' ? 'Comentario publicado.' : 'Comentario enviado a revisión editorial.') : (result.detail || 'No se pudo enviar.');
  if (response.ok) $('#commentBody').value = '';
}

$('#loginButton').addEventListener('click', async () => {
  if (localStorage.getItem(tokenKey)) {
    await fetch('/api/logout', {method:'POST', headers:authHeaders()});
    localStorage.removeItem(tokenKey);
    $('#loginButton').textContent = 'Iniciar sesión';
    return;
  }
  $('#loginDialog').showModal();
});
$('#loginForm').addEventListener('submit', async event => {
  event.preventDefault();
  const submitter = event.submitter;
  if (submitter?.value === 'cancel') {$('#loginDialog').close(); return;}
  const data = new FormData(event.currentTarget);
  const response = await fetch('/api/login', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:data.get('username'),password:data.get('password')})});
  const result = await response.json();
  if (!response.ok) {$('#loginStatus').textContent = result.detail; return;}
  localStorage.setItem(tokenKey,result.token);
  $('#loginStatus').textContent = `Sesión iniciada como ${result.username}`;
  setTimeout(() => $('#loginDialog').close(), 300);
  $('#loginButton').textContent = 'Cerrar sesión';
});

$('#generateButton').addEventListener('click', async () => {
  $('#generateStatus').textContent = 'Generando borrador...';
  const response = await fetch('/api/articles/generate', {method:'POST',headers:authHeaders({'Content-Type':'application/json'}),body:JSON.stringify({theme:$('#theme').value,lines:$('#initialLines').value,title:$('#draftTitle').value || null})});
  const result = await response.json();
  if (!response.ok) {$('#generateStatus').textContent=result.detail || 'Error al generar'; return;}
  $('#editTitle').value=result.title;
  $('#editSummary').value=result.summary;
  $('#editContent').value=result.content;
  $('#editTags').value=(result.tags || []).join(', ');
  $('#generateStatus').textContent='Borrador generado. Revisa antes de guardar.';
});

async function saveArticle(status) {
  const payload = {title:$('#editTitle').value,summary:$('#editSummary').value,content:$('#editContent').value,tags:$('#editTags').value.split(',').map(tag=>tag.trim()).filter(Boolean),status};
  let response;
  if (draftId) {
    response = await fetch(`/api/articles/${draftId}`,{method:'PUT',headers:authHeaders({'Content-Type':'application/json'}),body:JSON.stringify(payload)});
  } else {
    response = await fetch('/api/articles',{method:'POST',headers:authHeaders({'Content-Type':'application/json'}),body:JSON.stringify({theme:$('#theme').value || payload.title,lines:payload.content,title:payload.title})});
    if (response.ok) {draftId=(await response.json()).id; response=await fetch(`/api/articles/${draftId}`,{method:'PUT',headers:authHeaders({'Content-Type':'application/json'}),body:JSON.stringify(payload)});}
  }
  const result = await response.json();
  $('#generateStatus').textContent=response.ok ? (status === 'published' ? 'Artículo publicado.' : 'Borrador guardado.') : (result.detail || 'Error al guardar');
  if (response.ok && status === 'published') loadArticles();
}

$('#saveDraft').addEventListener('click', () => saveArticle('draft'));
$('#publishArticle').addEventListener('click', () => saveArticle('published'));

async function loadComments() {
  const response = await fetch('/api/comments', {headers:authHeaders()});
  if (!response.ok) {$('#commentList').innerHTML='<p>Inicia sesión como administrador o editor para revisar comentarios.</p>'; return;}
  const comments = await response.json();
  $('#commentList').innerHTML = comments.map(comment => `
    <article class="comment">
      <strong>${escapeHtml(comment.display_name)}</strong> · <span>${escapeHtml(comment.status)}</span>
      <blockquote>${escapeHtml(comment.body)}</blockquote>
      <p><b>Clasificación:</b> ${escapeHtml(comment.category)} · gravedad ${comment.severity}/5 · confianza ${Math.round(comment.confidence*100)}%</p>
      <p>${escapeHtml(comment.reason)}</p>
      <div class="comment-actions">
        <button data-moderate="approved" data-comment="${comment.id}">Aprobar</button>
        <button data-moderate="pending" data-comment="${comment.id}">Pendiente</button>
        <button data-moderate="rejected" data-comment="${comment.id}">Rechazar</button>
      </div>
    </article>`).join('') || '<p>No hay comentarios en cola.</p>';
  document.querySelectorAll('[data-moderate]').forEach(button => button.addEventListener('click', async () => {
    await fetch(`/api/comments/${button.dataset.comment}/moderate`,{method:'POST',headers:authHeaders({'Content-Type':'application/json'}),body:JSON.stringify({status:button.dataset.moderate,reason:'Decisión registrada por moderador humano'})});
    loadComments();
  }));
}

loadArticles();
