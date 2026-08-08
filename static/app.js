const topicInput = document.getElementById('topic');
const runButton = document.getElementById('runButton');
const statusLine = document.getElementById('status');
const errorBox = document.getElementById('error');
const resultsBox = document.getElementById('results');
const tabContent = document.getElementById('tabContent');
const tabs = Array.from(document.querySelectorAll('.tab'));

let activeResult = null;
let activeTab = 'facts';
let pollTimer = null;

const labels = {
  facts: 'Facts — Researcher',
  draft: 'First Draft — Writer',
  critique: "Editor's Notes — Editor",
  final_article: 'Final Article — Writer',
};

function setError(message) {
  errorBox.textContent = message || '';
  errorBox.hidden = !message;
}

function renderTab() {
  if (!activeResult) return;
  tabContent.textContent = `${labels[activeTab]}\n\n${activeResult[activeTab] || ''}`;
  tabs.forEach((tab) => tab.classList.toggle('active', tab.dataset.tab === activeTab));
}

tabs.forEach((tab) => {
  tab.addEventListener('click', () => {
    activeTab = tab.dataset.tab;
    renderTab();
  });
});

async function pollStatus(jobId) {
  try {
    const response = await fetch(`/api/status/${jobId}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Unable to fetch job status.');

    statusLine.textContent = data.message || data.status;

    if (data.status === 'completed') {
      clearInterval(pollTimer);
      pollTimer = null;
      runButton.disabled = false;
      activeResult = data.result;
      resultsBox.hidden = false;
      activeTab = 'facts';
      renderTab();
    } else if (data.status === 'failed') {
      clearInterval(pollTimer);
      pollTimer = null;
      runButton.disabled = false;
      setError(data.error || data.message || 'The newsroom pipeline failed.');
    }
  } catch (error) {
    clearInterval(pollTimer);
    pollTimer = null;
    runButton.disabled = false;
    setError(error.message);
  }
}

async function runNewsroom() {
  const topic = topicInput.value.trim();
  if (!topic) {
    setError('Please enter a topic.');
    return;
  }

  setError('');
  resultsBox.hidden = true;
  activeResult = null;
  runButton.disabled = true;
  statusLine.textContent = 'Queued...';

  try {
    const response = await fetch('/api/report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Unable to start the newsroom.');

    pollStatus(data.job_id);
    pollTimer = setInterval(() => pollStatus(data.job_id), 1500);
  } catch (error) {
    runButton.disabled = false;
    setError(error.message);
    statusLine.textContent = 'Ready.';
  }
}

runButton.addEventListener('click', runNewsroom);
topicInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') runNewsroom();
});
