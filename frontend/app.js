const API_BASE = 'http://127.0.0.1:8001';

const form = document.getElementById('profile-form');
const resultsSection = document.getElementById('results');
const analysisResult = document.getElementById('analysis-result');
const resumeResult = document.getElementById('resume-result');
const roadmapResult = document.getElementById('roadmap-result');
const resumeFile = document.getElementById('resumeFile');
const resumeStatus = document.getElementById('resume-status');
const pdfFiles = document.getElementById('pdfFiles');
const pdfStatus = document.getElementById('pdf-status');
const documentList = document.getElementById('document-list');
const question = document.getElementById('question');
const chatResult = document.getElementById('chat-result');

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]));
}

async function refreshDocuments() {
  const response = await fetch(`${API_BASE}/documents`);
  if (!response.ok) throw new Error(`API returned ${response.status}`);
  const documents = await response.json();
  documentList.innerHTML = documents.length ? documents.map((document) => `
    <div class="document-item"><strong>${document.filename}</strong>
      <span>${document.processing_status} · ${document.page_count} pages · ${document.chunk_count} chunks</span>
      <button type="button" data-delete="${document.document_id}" aria-label="Delete ${document.filename}">Delete</button>
    </div>`).join('') : '<p class="muted">No PDFs indexed yet.</p>';
  documentList.querySelectorAll('[data-delete]').forEach((button) => button.addEventListener('click', async () => {
    await fetch(`${API_BASE}/documents/${button.dataset.delete}`, { method: 'DELETE' });
    refreshDocuments();
  }));
}

pdfFiles.addEventListener('change', async () => {
  if (!pdfFiles.files.length) return;
  const invalidFile = [...pdfFiles.files].find((file) => !file.name.toLowerCase().endsWith('.pdf'));
  if (invalidFile) {
    pdfStatus.textContent = `${invalidFile.name} is not a PDF. Choose a file with a .pdf extension.`;
    pdfFiles.value = '';
    return;
  }
  const formData = new FormData();
  [...pdfFiles.files].forEach((file) => formData.append('files', file));
  pdfStatus.textContent = 'Processing PDF(s)...';
  try {
    const response = await fetch(`${API_BASE}/documents/upload`, { method: 'POST', body: formData });
    if (!response.ok) throw new Error((await response.json()).detail || 'Upload failed');
    pdfStatus.textContent = 'PDF(s) indexed successfully.';
    refreshDocuments();
  } catch (error) { pdfStatus.textContent = error.message; }
});

document.getElementById('ask-question').addEventListener('click', async () => {
  if (!question.value.trim()) return;
  chatResult.classList.remove('hidden');
  chatResult.textContent = 'Searching cited passages...';
  try {
    const response = await fetch(`${API_BASE}/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: question.value }) });
    if (!response.ok) throw new Error(`API returned ${response.status}`);
    const result = await response.json();
    chatResult.innerHTML = `<p>${escapeHtml(result.answer)}</p><div class="citation-list">${(result.citations || []).map((citation) => `<span class="badge">Page ${escapeHtml(citation.page)} · ${escapeHtml(citation.section || 'Document')}</span>`).join('')}</div>`;
  } catch (error) {
    chatResult.textContent = `Unable to reach the backend at ${API_BASE}. Start it with: uvicorn backend.api:app --reload --port 8001`;
  }
});

fetch(`${API_BASE}/health`).then((response) => {
  if (!response.ok) throw new Error('health check failed');
  document.getElementById('kb-health').textContent = 'Storage online';
}).catch(() => {
  document.getElementById('kb-health').textContent = 'Backend offline';
  documentList.innerHTML = `<p class="muted">Backend offline. Run <code>uvicorn backend.api:app --reload --port 8001</code>.</p>`;
});
refreshDocuments().catch(() => {});

function setIfEmpty(elementId, value) {
  const field = document.getElementById(elementId);
  if (!field) return;
  if (!field.value.trim() && value) {
    field.value = value;
  }
}

function populateFormFromResume(resumeData) {
  if (!resumeData) return;

  setIfEmpty('name', resumeData.name || '');
  setIfEmpty('email', resumeData.email || '');

  const skills = Array.isArray(resumeData.skills) ? resumeData.skills.join(', ') : '';
  setIfEmpty('skills', skills);

  const experience = Array.isArray(resumeData.experience) ? resumeData.experience.join(', ') : '';
  setIfEmpty('experience', experience);

  const projects = Array.isArray(resumeData.projects) ? resumeData.projects.join(', ') : '';
  setIfEmpty('projects', projects);

  if (resumeData.education && Array.isArray(resumeData.education) && resumeData.education.length) {
    resumeStatus.textContent = 'Resume details were filled in automatically. Review them and complete any missing fields manually.';
  } else {
    resumeStatus.textContent = 'Resume uploaded. Review the extracted details and complete missing fields manually.';
  }
}

function parseList(value) {
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`);
  }

  return response.json();
}

async function uploadResume(file) {
  if (!file) {
    return null;
  }

  const formData = new FormData();
  formData.append('file', file);
  formData.append('company_name', document.getElementById('company').value);
  formData.append('job_title', document.getElementById('jobTitle').value);
  formData.append('required_skills', document.getElementById('jobSkills').value);

  const response = await fetch(`${API_BASE}/upload-resume`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error(`Resume upload failed with status ${response.status}`);
  }

  const result = await response.json();
  populateFormFromResume(result.resume);
  return result;
}

function renderAnalysis(data) {
  const matching = data.matching_skills?.length ? data.matching_skills.map(escapeHtml).join(', ') : 'None';
  const missing = data.missing_skills?.length ? data.missing_skills.map(escapeHtml).join(', ') : 'None';

  analysisResult.innerHTML = `
    <div class="result-box">
      <p><span class="badge">Role</span> ${escapeHtml(data.target_role)}</p>
      <p><span class="badge">Company</span> ${escapeHtml(data.target_company)}</p>
      <p><span class="badge">Match</span> ${escapeHtml(data.match_percentage)}%</p>
      <p><strong>Matching Skills:</strong> ${matching}</p>
      <p><strong>Missing Skills:</strong> ${missing}</p>
    </div>
  `;
}

function renderResume(data) {
  const skills = data.skills?.length ? data.skills.map((skill) => `<li>${escapeHtml(skill)}</li>`).join('') : '<li>None</li>';

  resumeResult.innerHTML = `
    <div class="result-box">
      <p><strong>Candidate:</strong> ${escapeHtml(data.candidate_name)}</p>
      <p><strong>Target Role:</strong> ${escapeHtml(data.target_role)}</p>
      <p><strong>Summary:</strong> ${escapeHtml(data.professional_summary)}</p>
      <p><strong>Skills:</strong></p>
      <ul>${skills}</ul>
    </div>
  `;
}

function renderRoadmap(data) {
  if (!Array.isArray(data) || data.length === 0) {
    roadmapResult.innerHTML = '<div class="result-box"><p>No roadmap required.</p></div>';
    return;
  }

  const items = data
    .map(
      (item) => `
        <li class="roadmap-item">
          <strong>Priority ${escapeHtml(item.priority)}: ${escapeHtml(item.skill)}</strong><br>
          ${escapeHtml(item.goal)}<br>
          <em>${escapeHtml(item.action)}</em>
        </li>
      `
    )
    .join('');

  roadmapResult.innerHTML = `
    <div class="result-box">
      <ul class="roadmap-list">${items}</ul>
    </div>
  `;
}

resumeFile.addEventListener('change', async (event) => {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  try {
    const uploaded = await uploadResume(file);
    if (uploaded && uploaded.resume) {
      resumeStatus.textContent = 'Resume uploaded and parsed. Review the auto-filled fields and edit any missing details manually.';
    }
  } catch (error) {
    resumeStatus.textContent = 'Resume upload failed. You can still complete the form manually.';
  }
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();

  const payload = {
    name: document.getElementById('name').value,
    email: document.getElementById('email').value,
    skills: parseList(document.getElementById('skills').value),
    experience: parseList(document.getElementById('experience').value),
    projects: parseList(document.getElementById('projects').value),
    job: {
      company_name: document.getElementById('company').value,
      job_title: document.getElementById('jobTitle').value,
      required_skills: parseList(document.getElementById('jobSkills').value),
    },
  };

  try {
    const uploaded = resumeFile.files && resumeFile.files.length > 0 ? await uploadResume(resumeFile.files[0]) : null;
    const [analysis, resume, roadmap] = await Promise.all([
      postJson(`${API_BASE}/analyze`, payload),
      postJson(`${API_BASE}/resume`, payload),
      postJson(`${API_BASE}/roadmap`, payload),
    ]);

    if (uploaded && uploaded.analysis) {
      renderAnalysis(uploaded.analysis);
      renderResume(uploaded.resume_summary);
      renderRoadmap(uploaded.roadmap);
    } else {
      renderAnalysis(analysis);
      renderResume(resume);
      renderRoadmap(roadmap);
    }

    resultsSection.classList.remove('hidden');
  } catch (error) {
    analysisResult.innerHTML = `<div class="result-box"><p>Unable to connect to the analysis API. Start the backend server first.</p></div>`;
    resumeResult.innerHTML = `<div class="result-box"><p>${escapeHtml(error.message)}</p></div>`;
    roadmapResult.innerHTML = `<div class="result-box"><p>${escapeHtml(error.message)}</p></div>`;
    resultsSection.classList.remove('hidden');
  }
});
