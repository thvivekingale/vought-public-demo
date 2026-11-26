/* Vought frontend — no build step or third-party JS runtime required. */
const state = {
  view: 'home', courses: [], currentCourse: null, activeLessonId: null, user: null,
  courseTab: 'learn', reviewCards: [], reviewIndex: 0, reviewFlipped: false,
  searchTimer: null, quizAnswers: {}, transcriptLessonId: null, modalBusy: false, tutorMessages: {}
};
const $ = (selector, root=document) => root.querySelector(selector);
const $$ = (selector, root=document) => [...root.querySelectorAll(selector)];

async function api(path, options={}) {
  const config = { ...options, headers: { ...(options.headers || {}) } };
  if (config.body && typeof config.body !== 'string') {
    config.headers['Content-Type'] = 'application/json';
    config.body = JSON.stringify(config.body);
  }
  const response = await fetch(path, config);
  const type = response.headers.get('content-type') || '';
  const payload = type.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) throw new Error(payload?.error || `Request failed (${response.status})`);
  return payload;
}
function esc(value='') { return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function shortText(value='', n=130) { const text=String(value||'').trim(); return text.length>n?text.slice(0,n).trimEnd()+'…':text; }
function fmtDuration(seconds=0) { seconds=Number(seconds)||0; if(!seconds)return 'Length not available'; const h=Math.floor(seconds/3600),m=Math.floor((seconds%3600)/60); return h?`${h}h ${m}m`:`${m} min`; }
function fmtTime(seconds) { const s=Math.max(0,Math.floor(Number(seconds)||0)); const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),r=s%60; return h?`${h}:${String(m).padStart(2,'0')}:${String(r).padStart(2,'0')}`:`${m}:${String(r).padStart(2,'0')}`; }
function toast(message, type='success') { const stack=$('#toastStack'); const node=document.createElement('div');node.className=`toast ${type}`;node.textContent=message;stack.appendChild(node);setTimeout(()=>node.remove(),3400); }
function courseGlyph(index=0) { return String(index+1).padStart(2,'0'); }
function renderLearningMap(courses=[], next=null) {
  if (!courses.length) return `<div class="learning-map learning-map-empty"><div class="map-top"><span>YOUR COURSE PATH</span><span>NOT STARTED</span></div><div class="map-empty-copy"><span class="map-empty-mark">＋</span><strong>Your first course starts with one source.</strong><small>Add a video or playlist to build your learning path.</small></div><div class="map-foot"><span>COLLECT → ORGANIZE → LEARN</span><span class="map-signal">●</span></div></div>`;
  const current = courses.find(c => c.id === next?.course_id) || courses[0];
  const nodes = courses.slice(0, 3).map((course, index) => {
    const pct = Math.max(0, Math.min(100, Number(course.progress) || 0));
    const active = course.id === current.id;
    const stateClass = pct >= 100 ? 'complete' : active ? 'active' : '';
    return `<div class="map-node ${stateClass}"><span>${String(index + 1).padStart(2, '0')}</span><b>${esc(shortText(course.title, 29))}</b><small>${Number(course.lesson_count) || 0} lessons · ${pct}% complete</small></div>`;
  }).join('');
  return `<div class="learning-map"><div class="map-top"><span>YOUR COURSE LIBRARY</span><span>${courses.length} ${courses.length===1?'COURSE':'COURSES'}</span></div><div class="map-track">${nodes}</div><div class="map-foot"><span>LIVE FROM YOUR LIBRARY</span><span class="map-signal">●</span></div></div>`;
}
function getAllLessons(course) { return (course?.chapters||[]).flatMap(ch=>ch.lessons||[]); }
function getLesson(course, id) { return getAllLessons(course).find(l=>l.id===id); }
function getCurrentLesson() { return getLesson(state.currentCourse,state.activeLessonId); }
function setView(view) {
  state.view=view; state.currentCourse=null;
  $$('.nav-item[data-view]').forEach(el=>el.classList.toggle('active',el.dataset.view===view));
  const names={home:'Overview',courses:'My learning',notes:'My notes',review:'Revision studio',settings:'Settings & integrations'};
  $('#breadcrumbCurrent').textContent=names[view]||'Workspace';
  render(); closeMobileNav();
}
function updateSidebar() {
  $('#navCourseCount').textContent=state.courses.length;
  const target=$('#sidebarCourses');
  if(!state.courses.length){target.innerHTML='<div class="sidebar-empty">Your courses will appear here.</div>';return;}
  target.innerHTML=state.courses.slice(0,7).map(c=>`<button class="sidebar-course" data-open-course="${esc(c.id)}"><span class="course-dot"></span><span>${esc(c.title)}</span></button>`).join('');
}
async function refreshData() {
  const data=await api('/api/dashboard');
  state.courses=data.courses||[];
  updateSidebar();
  return data;
}
async function render() {
  const page=$('#pageContainer');
  page.innerHTML='<div class="loading-state"><div class="loader"></div><span>Loading your learning space…</span></div>';
  try {
    if(state.view==='course' && state.currentCourse) { page.innerHTML=renderCourse(state.currentCourse); return; }
    if(state.view==='home') { const data=await api('/api/dashboard'); state.courses=data.courses||[]; updateSidebar(); page.innerHTML=renderHome(data); }
    else if(state.view==='courses') { await refreshData(); page.innerHTML=renderCourses(); }
    else if(state.view==='notes') { const data=await api('/api/notes'); page.innerHTML=renderNotesPage(data.notes||[]); }
    else if(state.view==='review') { const data=await api('/api/review'); state.reviewCards=data.cards||[]; if(state.reviewIndex>=state.reviewCards.length)state.reviewIndex=0; page.innerHTML=renderReview(); }
    else if(state.view==='settings') { const data=await api('/api/settings'); page.innerHTML=renderSettings(data); }
    else { page.innerHTML=renderHome(await api('/api/dashboard')); }
  } catch(error) { page.innerHTML=`<div class="empty-card"><div class="empty-illustration">!</div><h4>Something interrupted the workspace</h4><p>${esc(error.message)}</p><button class="btn btn-secondary btn-small" data-action="retry">Try again</button></div>`; }
}
function renderHome(data) {
  const stats=data.stats||{}; const courses=data.courses||[]; const next=data.continue_learning;
  const cards=courses.slice(0,4).map((c,i)=>courseCard(c,i)).join('');
  return `<div class="page-heading"><div><div class="eyebrow">YOUR LEARNING SPACE</div><h1>Make learning <span class="heading-accent">intentional.</span></h1><p>Bring the videos you follow into one clear path. Keep the lesson, your notes and the next step together.</p></div><button class="btn btn-primary" data-action="add-course"><span aria-hidden="true">＋</span> Create a course</button></div>
  <section class="hero-banner"><div class="hero-content"><div class="hero-kicker">THE COURSE, NOT JUST THE PLAYLIST</div><h2>From watch later<br/>to well learned.</h2><p>Build a curriculum from the videos you choose. Add transcript context, record what matters and return to it with active recall.</p><div class="hero-actions"><button class="btn btn-primary" data-action="add-course">Build a course <span aria-hidden="true">↗</span></button><button class="btn hero-secondary" data-action="quick-guide">See the workflow</button></div></div><div class="hero-art">${renderLearningMap(courses,next)}</div></section>
  <section class="stat-grid"><div class="stat-card"><div class="stat-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h5"/></svg></div><div class="stat-copy"><span>Courses in library</span><strong>${stats.courses||0}</strong></div></div><div class="stat-card"><div class="stat-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg></div><div class="stat-copy"><span>Lessons completed</span><strong>${stats.completed||0}<small>/ ${stats.lessons||0}</small></strong></div></div><div class="stat-card"><div class="stat-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg></div><div class="stat-copy"><span>Time recorded</span><strong>${stats.study_hours||0}<small>hrs</small></strong></div></div><div class="stat-card"><div class="stat-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19V5M4 19h16M8 16v-5M13 16V8M18 16V4"/></svg></div><div class="stat-copy"><span>Course completion</span><strong>${stats.progress||0}<small>%</small></strong></div></div></section>
  <div class="dashboard-grid"><section><div class="section-head"><div><h3>Your courses</h3><p>Continue a course or bring in something new.</p></div><button class="text-link" data-nav="courses">View all courses <span aria-hidden="true">→</span></button></div>${courses.length?`<div class="course-grid">${cards}</div>`:`<div class="empty-card"><div class="empty-illustration">01</div><h4>Your learning library starts here</h4><p>Import a playlist, add a video or build a course around a skill you want to master.</p><button class="btn btn-primary btn-small" data-action="add-course">Create your first course</button></div>`}</section>
  <aside><div class="section-head"><div><h3>Continue learning</h3><p>Your next unfinished lesson.</p></div></div>${next?`<div class="continue-card"><div class="continue-top"><span class="mini-label">UP NEXT</span><span class="continue-badge">IN PROGRESS</span></div><div class="continue-main"><div class="continue-thumb"><div class="play-circle" aria-hidden="true">▶</div></div><div class="continue-meta"><div class="continue-course-name">${esc(next.course_title)} · ${esc(next.chapter_title)}</div><div class="continue-lesson">${esc(next.lesson.title)}</div><button class="btn btn-primary btn-small" data-open-course="${esc(next.course_id)}" data-open-lesson="${esc(next.lesson.id)}">Resume lesson <span aria-hidden="true">→</span></button></div></div></div>`:`<div class="continue-card"><div class="continue-top"><span class="mini-label">READY WHEN YOU ARE</span></div><div class="continue-thumb"><div class="play-circle" aria-hidden="true">＋</div></div><h4 class="continue-title">Build a learning habit, one lesson at a time.</h4><p class="continue-sub">Your next lesson will appear here when you add a course.</p><button class="btn btn-secondary btn-small" data-action="add-course">Add learning material</button></div>`}</aside></div>`;
}
function courseCard(course,index=0) {
  const pct=Number(course.progress)||0;
  return `<article class="course-card" role="link" tabindex="0" aria-label="Open course: ${esc(course.title)}" data-open-course="${esc(course.id)}"><div class="course-card-top"><div class="course-cover">${courseGlyph(index)}</div><div style="min-width:0;flex:1"><h4>${esc(course.title)}</h4><div class="course-meta"><span>${course.lesson_count||0} lessons</span><i></i><span>${esc(course.level||'Beginner')}</span></div></div></div><div class="progress-label"><span>Course progress</span><strong>${pct}%</strong></div><div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div><div class="course-card-bottom"><span>${course.completed_count||0} of ${course.lesson_count||0} completed</span><span class="course-card-cta">Open course <span aria-hidden="true">↗</span></span></div></article>`;
}
function renderCourses() {
  return `<div class="page-heading"><div><div class="eyebrow">YOUR PERSONAL LIBRARY</div><h1>My learning</h1><p>Every playlist, video, and skill path you are working through.</p></div><button class="btn btn-primary" data-action="add-course">＋ Create a course</button></div>${state.courses.length?`<div class="section-head"><div><h3>All courses <span style="color:#5f685f;font-weight:500">(${state.courses.length})</span></h3><p>Choose a course to open its learning workspace.</p></div></div><div class="course-grid">${state.courses.map(courseCard).join('')}</div>`:`<div class="empty-card"><div class="empty-illustration">▤</div><h4>No courses yet</h4><p>Start with a YouTube playlist or build a course from individual videos.</p><button class="btn btn-primary btn-small" data-action="add-course">Create a course</button></div>`}`;
}
function findChapterAndLesson(course, lessonId) {
  for (const ch of course.chapters||[]) for (const lesson of ch.lessons||[]) if(lesson.id===lessonId)return {chapter:ch,lesson};
  return {chapter:course.chapters?.[0],lesson:course.chapters?.[0]?.lessons?.[0]};
}
function openCourse(courseId, lessonId=null) {
  const course=state.courses.find(c=>c.id===courseId);
  if(!course){toast('Course could not be found.','error');return;}
  state.currentCourse=course;state.view='course';state.activeLessonId=lessonId||getAllLessons(course).find(l=>!l.completed)?.id||getAllLessons(course)[0]?.id||null;state.courseTab='learn';state.quizAnswers={};
  $$('.nav-item[data-view]').forEach(el=>el.classList.remove('active'));
  $('#breadcrumbCurrent').textContent=course.title;
  render();closeMobileNav();
}
function renderCourse(course) {
  const pct=course.progress||0; const lessons=getAllLessons(course); const {chapter,lesson}=findChapterAndLesson(course,state.activeLessonId);state.activeLessonId=lesson?.id||null;
  const sidebar=(course.chapters||[]).map(ch=>`<div class="outline-chapter"><div class="chapter-label"><span>${esc(ch.title)}</span><span>${(ch.lessons||[]).filter(l=>l.completed).length}/${(ch.lessons||[]).length}</span></div>${(ch.lessons||[]).map(l=>`<button class="outline-lesson ${l.id===lesson?.id?'active':''} ${l.completed?'done':''}" data-select-lesson="${esc(l.id)}"><span class="lesson-status">${l.completed?'✓':(l.id===lesson?.id?'•':'')}</span><span class="outline-lesson-copy"><strong>${esc(l.title)}</strong><small>${l.video_id?'Video lesson':'Custom lesson'}${l.duration_seconds?' · '+fmtDuration(l.duration_seconds):''}</small></span></button>`).join('')}</div>`).join('');
  const content=lesson?renderLessonContent(lesson):`<div class="empty-transcript"><strong>This course is ready for its first lesson.</strong>Add a video lesson or create a custom lesson to begin.</div>`;
  return `<div class="course-header"><div class="course-header-content"><div class="eyebrow">YOUR COURSE · ${esc(course.level||'BEGINNER').toUpperCase()}</div><h1>${esc(course.title)}</h1><p>${esc(course.goal||course.description||'A structured path built from the videos you want to learn from.')}</p><div class="course-header-bottom"><span>${course.completed_count||0}/${course.lesson_count||0} lessons complete</span><div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div><span>${pct}% complete</span></div><div class="course-actions"><button class="btn btn-secondary btn-small" data-action="rename-course">✎ Rename</button><button class="btn btn-secondary btn-small" data-action="add-lesson">＋ Add lesson</button><button class="btn btn-primary btn-small" data-action="delete-course">Delete course</button></div></div></div>
  <div class="learning-layout"><aside class="outline-panel"><div class="outline-head"><strong>Course outline</strong><span>${lessons.length} lessons</span></div>${sidebar||'<div class="empty-transcript">No lessons yet.</div>'}<button class="btn btn-secondary btn-small outline-add" data-action="add-lesson">＋ Add a lesson</button></aside><section class="lesson-panel">${lesson?`<div class="lesson-topline"><div><div class="eyebrow">${esc(chapter?.title||'LESSON')}</div><h2>${esc(lesson.title)}</h2></div><span class="lesson-duration">${lesson.duration_seconds?fmtDuration(lesson.duration_seconds):'Self-paced'}</span></div><div class="lesson-tabs"><button class="lesson-tab ${state.courseTab==='learn'?'active':''}" data-tab="learn">Learn</button><button class="lesson-tab ${state.courseTab==='transcript'?'active':''}" data-tab="transcript">Transcript ${lesson.transcript_text?'✓':''}</button><button class="lesson-tab ${state.courseTab==='notes'?'active':''}" data-tab="notes">My notes</button><button class="lesson-tab ${state.courseTab==='study'?'active':''}" data-tab="study">Study kit ${lesson.study_pack&&lesson.study_pack.flashcards?.length?'✦':''}</button><button class="lesson-tab ${state.courseTab==='tutor'?'active':''}" data-tab="tutor">Ask local AI</button></div><div class="lesson-content">${content}</div>`:`<div class="lesson-content">${content}</div>`}</section></div>`;
}
function renderLessonContent(lesson) {
  if(state.courseTab==='transcript')return renderTranscriptTab(lesson);
  if(state.courseTab==='notes')return renderNotesTab(lesson);
  if(state.courseTab==='study')return renderStudyTab(lesson);
  if(state.courseTab==='tutor')return renderTutorTab(lesson);
  const embed=lesson.video_id?`<iframe src="https://www.youtube.com/embed/${encodeURIComponent(lesson.video_id)}?playsinline=1&rel=0" title="${esc(lesson.title)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>`:`<div class="video-placeholder"><div class="big-play">▶</div><strong>${esc(lesson.title)}</strong><span>This is a custom lesson. Add a YouTube video URL to attach a player.</span></div>`;
  const next=getAllLessons(state.currentCourse); const index=next.findIndex(x=>x.id===lesson.id); const hasPrev=index>0,hasNext=index>=0&&index<next.length-1;
  const progressPct=lesson.duration_seconds?Math.min(100,Math.round((lesson.progress_seconds||0)/lesson.duration_seconds*100)):0;
  return `<div class="video-frame">${embed}</div><div class="video-frame-footer"><span>${lesson.video_id?'Watching through YouTube’s official player':'Independent learning lesson'}</span>${lesson.url?`<a href="${esc(lesson.url)}" target="_blank" rel="noopener">Open on YouTube ↗</a>`:''}</div><div class="lesson-description"><h4>About this lesson</h4><p>${esc(lesson.description||'No description has been added yet. Add a transcript to create structured notes, key concepts, flashcards and knowledge checks.')}</p></div>${lesson.duration_seconds?`<div class="progress-label" style="margin-top:16px"><span>My watch progress · update manually</span><strong id="watchProgressLabel">${progressPct}%</strong></div><input id="watchProgress" type="range" min="0" max="100" value="${progressPct}" style="width:100%;accent-color:var(--blue)" data-lesson="${esc(lesson.id)}" data-duration="${lesson.duration_seconds}" />` :''}<div class="lesson-actions-row"><label class="complete-toggle"><input type="checkbox" data-action="toggle-complete" data-lesson="${esc(lesson.id)}" ${lesson.completed?'checked':''}/> Mark this lesson as complete</label><div style="display:flex;gap:7px"><button class="btn btn-secondary btn-small" data-action="previous-lesson" ${hasPrev?'':'disabled'}>← Previous</button><button class="btn btn-primary btn-small" data-action="next-lesson" ${hasNext?'':'disabled'}>Next lesson →</button></div></div>`;
}
function renderTranscriptTab(lesson) {
  const segments=lesson.transcript_segments||[];
  return `<div class="transcript-toolbar"><div><div class="eyebrow">SOURCE MATERIAL</div><strong style="font:700 12px var(--display);color:#202822">Lesson transcript</strong><div class="muted-text" style="font-size:9px;margin-top:4px">${lesson.transcript_text?`${segments.length} transcript segments · ${esc(lesson.transcript_source||'Imported transcript')}`:'No transcript added yet'}</div></div><button class="btn btn-secondary btn-small" data-action="upload-transcript">↑ Upload .VTT / .SRT</button></div><div class="panel-note"><strong>Transcript access note:</strong> YouTube does not make every caption track available to third-party apps. Paste the transcript or upload a caption file you are allowed to use. Timestamps in VTT/SRT files become clickable jump points.</div><textarea class="notes-area" id="transcriptText" style="min-height:145px" placeholder="Paste a transcript here…\n\nYou can paste plain text, WebVTT (.vtt), or SubRip (.srt).">${esc(lesson.transcript_text||'')}</textarea><div class="note-footer"><span>Stored in your local course library.</span><button class="btn btn-primary btn-small" data-action="save-transcript" data-lesson="${esc(lesson.id)}">Save transcript</button></div>${segments.length?`<div class="study-section"><h3>Timestamped segments</h3><div class="transcript-segments">${segments.map((s,i)=>`<div class="transcript-segment"><div>${s.start===null?'<span style="color:#687267">—</span>':`<button class="timestamp-btn" data-seek="${Number(s.start)||0}">${fmtTime(s.start)}</button>`}</div><div>${esc(s.text)}</div></div>`).join('')}</div></div>`:''}`;
}
function renderNotesTab(lesson) {
  return `<div class="notes-toolbar"><div><div class="eyebrow">YOUR PERSONAL KNOWLEDGE BASE</div><strong style="font:700 12px var(--display);color:#202822">Lesson notes</strong></div><span class="muted-text">Private · stored locally</span></div><div class="panel-note">Capture your own explanation, examples, questions, and action points. Notes stay attached to this lesson so you can find them later.</div><textarea class="notes-area" id="lessonNotes" placeholder="What did you learn?\n\n• Key idea\n• Example or application\n• What is still unclear?\n• One thing to practise…">${esc(lesson.notes||'')}</textarea><div class="note-footer"><span id="noteSaveStatus">${lesson.notes?'Last saved notes are loaded.':'No notes saved yet.'}</span><button class="btn btn-primary btn-small" data-action="save-notes" data-lesson="${esc(lesson.id)}">Save notes</button></div>`;
}
function renderStudyTab(lesson) {
  const pack=lesson.study_pack||{};
  if(!pack.summary&&!pack.flashcards?.length&&!pack.quiz?.length&&!pack.key_terms?.length)return `<div class="study-empty"><div class="study-icon">✳</div><h3>Turn this lesson into a study kit</h3><p>Build a concise summary, key terms, active-recall flashcards, and a quick knowledge check from the transcript. With Ollama installed, generation runs on your own machine.</p><button class="btn btn-primary btn-small" data-action="generate-pack" data-lesson="${esc(lesson.id)}">✦ Generate study kit</button></div>`;
  const flashcards=(pack.flashcards||[]).map((f,i)=>{const id=`${lesson.id}-${i}`;const flipped=state.flippedPackCard===id;return `<button class="flashcard ${flipped?'revealed':''}" data-action="flip-pack-card" data-card="${esc(id)}"><small>${flipped?'ANSWER':'FLASHCARD · TAP TO REVEAL'}</small><strong>${esc(flipped?f.back:f.front)}</strong></button>`}).join('');
  const terms=(pack.key_terms||[]).map(t=>`<div class="term-card"><strong>${esc(t.term)}</strong><p>${esc(t.definition)}</p></div>`).join('');
  const quiz=(pack.quiz||[]).map((q,i)=>{const answer=state.quizAnswers[i];return `<div class="quiz-item"><h4>${i+1}. ${esc(q.question)}</h4><div class="quiz-options">${(q.options||[]).map((o,j)=>`<button class="quiz-option ${answer===j?(j===Number(q.answer_index)?'correct':'wrong'):''}" data-action="answer-quiz" data-q="${i}" data-a="${j}" ${answer!==undefined?'disabled':''}>${String.fromCharCode(65+j)}. ${esc(o)}</button>`).join('')}</div>${answer!==undefined?`<div class="quiz-feedback">${answer===Number(q.answer_index)?'Correct. ':'Not quite. '}${esc(q.explanation||'Review the transcript and try again.')}</div>`:''}</div>`}).join('');
  return `<div class="study-pack-header"><div><div class="eyebrow">ACTIVE LEARNING</div><strong style="font:700 13px var(--display);color:#202822">Your lesson study kit</strong></div><div><small>${esc(pack.generation_label||'Study pack')}</small> <button class="text-link" data-action="generate-pack" data-lesson="${esc(lesson.id)}">Regenerate ↻</button></div></div><div class="study-section"><h3>Lesson summary</h3><div class="summary-box">${esc(pack.summary||'No summary available.')}</div></div>${terms?`<div class="study-section"><h3>Key concepts & terminology</h3><div class="term-grid">${terms}</div></div>`:''}${flashcards?`<div class="study-section"><h3>Flashcards <span class="muted-text">· tap to reveal</span></h3><div class="flashcard-grid">${flashcards}</div></div>`:''}${quiz?`<div class="study-section"><h3>Knowledge check</h3>${quiz}</div>`:''}${!terms&&!flashcards&&!quiz?'<div class="panel-note">The local model returned a summary but no additional study materials.</div>':''}`;
}
function renderTutorTab(lesson) {
  const messages=state.tutorMessages[lesson.id]||(state.tutorMessages[lesson.id]=[]);
  if(!lesson.transcript_text)return `<div class="study-empty"><div class="study-icon">AI</div><h3>Give the local tutor a source to work from</h3><p>Import this lesson's transcript first. The tutor runs through Ollama on your computer and answers from the transcript and your saved notes.</p><button class="btn btn-primary btn-small" data-tab="transcript">Open transcript</button></div>`;
  const conversation=messages.length?messages.map(m=>`<article class="tutor-message ${m.role==='assistant'?'assistant':'user'}"><small>${m.role==='assistant'?'VOUGHT LOCAL TUTOR':'YOU'}</small><p>${esc(m.content).replace(/\n/g,'<br>')}</p>${m.model?`<small class="tutor-model">LOCAL MODEL · ${esc(m.model)}</small>`:''}</article>`).join(''):`<div class="tutor-intro"><strong>Ask about this lesson.</strong><p>Ask for a simpler explanation, a worked example, a comparison, or a recap. Answers are generated locally from this lesson's transcript and notes.</p><div class="tutor-prompts"><button type="button" class="btn btn-secondary btn-small" data-tutor-prompt="Explain the main idea in simple steps.">Explain the main idea</button><button type="button" class="btn btn-secondary btn-small" data-tutor-prompt="What are the most important concepts I should remember?">Key concepts</button><button type="button" class="btn btn-secondary btn-small" data-tutor-prompt="Give me one practical example based only on this lesson.">Give an example</button></div></div>`;
  return `<div class="tutor-shell"><div class="tutor-heading"><div><div class="eyebrow">PRIVATE · LOCAL INFERENCE</div><h3>Ask your lesson</h3><p>Model: Ollama · Source: current lesson transcript and notes</p></div><span class="integration-status ready">LOCAL ONLY</span></div><div class="tutor-conversation" id="tutorConversation" aria-live="polite">${conversation}</div><form class="tutor-form" id="tutorForm" data-lesson="${esc(lesson.id)}"><label class="sr-only" for="tutorQuestion">Ask a question about this lesson</label><textarea id="tutorQuestion" name="question" maxlength="2000" required placeholder="Ask a question about this lesson…" rows="3"></textarea><div class="tutor-form-footer"><span>Answers may be wrong. Check important details against the source.</span><button class="btn btn-primary btn-small" type="submit">Ask local model →</button></div><div class="tutor-error" id="tutorError" role="status" aria-live="polite"></div></form></div>`;
}

function renderNotes(notes) {
  if(!notes.length)return `<div class="empty-card"><div class="empty-illustration">▧</div><h4>Your notes live here</h4><p>Save notes from any lesson. They will be collected into one searchable knowledge space.</p><button class="btn btn-secondary btn-small" data-nav="courses">Explore my courses</button></div>`;
  return `<div class="note-list">${notes.map(n=>`<article class="note-entry" role="link" tabindex="0" aria-label="Open lesson notes: ${esc(n.lesson_title)}" data-open-course="${esc(n.course_id)}" data-open-lesson="${esc(n.lesson_id)}"><div class="note-entry-top"><div><h3>${esc(n.lesson_title)}</h3><small>${esc(n.course_title)} · ${esc(n.chapter_title)}</small></div><span style="color:#5f685f;font-size:15px">↗</span></div><p>${esc(n.notes)}</p></article>`).join('')}</div>`;
}
function renderNotesPage(notes) {return `<div class="page-heading"><div><div class="eyebrow">YOUR KNOWLEDGE BASE</div><h1>My notes</h1><p>Your learning thoughts, examples, and explanations in one place.</p></div><button class="btn btn-secondary" data-nav="courses">Browse courses →</button></div>${renderNotes(notes)}`;}
function renderReview() {
  const card=state.reviewCards[state.reviewIndex];
  if(!card)return `<div class="page-heading"><div><div class="eyebrow">SPACED PRACTICE</div><h1>Revision studio</h1><p>Come back to your concepts using active recall, not just re-reading.</p></div></div><div class="review-empty"><div class="empty-illustration">✳</div><h3>Your revision deck is waiting</h3><p>Generate a study kit from a lesson transcript. Its flashcards will automatically appear here for practice.</p><button class="btn btn-primary btn-small" data-nav="courses">Open a course</button></div>`;
  return `<div class="page-heading"><div><div class="eyebrow">SPACED PRACTICE</div><h1>Revision studio</h1><p>Recall first. Reveal second. Repeat until the concept sticks.</p></div><span class="integration-status ready">${state.reviewCards.length} cards ready</span></div><div class="review-layout"><section class="review-main"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><span class="eyebrow">${esc(card.course_title)} · ${esc(card.lesson_title)}</span><span class="muted-text">Card ${state.reviewIndex+1} of ${state.reviewCards.length}</span></div><div class="review-card ${state.reviewFlipped?'flipped':''}" id="reviewCard" data-action="flip-review"><small>${state.reviewFlipped?'ANSWER':'QUESTION · THINK BEFORE REVEALING'}</small><strong>${esc(state.reviewFlipped?card.back:card.front)}</strong><p>${state.reviewFlipped?'Tap to see the question again':'Tap card or use the reveal button'}</p></div><div class="review-count">${Math.round((state.reviewIndex+1)/state.reviewCards.length*100)}% through this deck</div><div class="review-controls"><button class="btn btn-secondary btn-small" data-action="review-prev">← Previous</button><button class="btn btn-primary btn-small" data-action="flip-review">${state.reviewFlipped?'Show question':'Reveal answer'}</button><button class="btn btn-secondary btn-small" data-action="review-next">Next →</button></div></section><aside class="review-stats"><h3>Practice session</h3><div class="review-stat"><span>Cards in this deck</span><strong>${state.reviewCards.length}</strong></div><div class="review-stat"><span>Current position</span><strong>${state.reviewIndex+1}/${state.reviewCards.length}</strong></div><div class="review-stat"><span>Learning mode</span><strong>Active recall</strong></div><div class="panel-note" style="margin-top:15px;margin-bottom:0">Tip: say the answer out loud before revealing the back. Struggling is part of remembering.</div></aside></div>`;
}
function renderSettings(data) {
  const youtube=data.youtube_api_configured;
  const ollama=data.ollama_ready;
  const models=data.ollama_models||[];
  const selected=data.selected_model||'';
  return `<div class="page-heading"><div><div class="eyebrow">LOCAL CONFIGURATION</div><h1>Settings & integrations</h1><p>Local storage, local AI and optional YouTube metadata. No hosted AI provider is configured in this edition.</p></div><span class="integration-status ready">OPEN SOURCE · LOCAL</span></div>
  <div class="settings-grid">
  <section class="settings-card"><h3>Ollama / local model runtime</h3><p>Study kits and the lesson tutor run on your computer. Vought sends prompts only to the Ollama address shown below; no cloud AI provider is called.</p><div class="integration-row"><div class="integration-info"><div class="integration-logo" aria-hidden="true">AI</div><div><strong>Ollama ${ollama?'connected':'not detected'}</strong><small>${esc(data.ollama_url)} · ${esc(data.ollama_version||'Not detected')}</small></div></div><span class="integration-status ${ollama?'ready':''}">${ollama?'Ready':'Offline'}</span></div>
  ${ollama?`<div class="form-field local-model-field"><label for="ollamaModelSelect">ACTIVE LOCAL MODEL</label><select id="ollamaModelSelect">${models.map(m=>`<option value="${esc(m)}" ${m===selected?'selected':''}>${esc(m)}</option>`).join('')}</select><button class="btn btn-primary btn-small" data-action="save-ollama-model">Use selected model</button></div><p class="form-hint">Installed models: ${models.map(esc).join(', ')}. Context window setting: ${Number(data.num_ctx)||8192} tokens.</p>`:`<div class="local-setup-block"><strong>1. Install Ollama</strong><p>Download and install the Ollama desktop app for your operating system.</p><a class="text-link" href="https://ollama.com/download" target="_blank" rel="noopener">Official Ollama download ↗</a><strong>2. Download a model</strong><code>ollama pull qwen3:4b</code><p>Qwen3 4B is a practical starting point for mixed Hindi/English learning on a modest machine. Models use disk space and local RAM/VRAM; choose based on your hardware.</p><strong>3. Return here</strong><p>Keep Ollama running, refresh Settings and choose the installed model.</p></div>`}
  <div class="settings-actions"><button class="btn btn-secondary btn-small" data-action="refresh-settings">↻ Check Ollama again</button></div><div class="warning-note">No model is bundled or downloaded automatically. You choose and download the weights yourself. If Ollama is unavailable, Vought uses a clearly labelled offline extractive study-pack fallback; the AI tutor requires Ollama.</div></section>
  <section class="settings-card"><h3>Recommended local models</h3><p>These are examples from the Ollama model library. Actual memory requirements depend on quantization, context length and other running applications.</p><div class="model-recommendation"><strong>Qwen3 · 4B</strong><small>Good balance for everyday explanations and multilingual study</small><code>ollama pull qwen3:4b</code></div><div class="model-recommendation"><strong>Gemma 3 · 4B</strong><small>Compact general-purpose alternative</small><code>ollama pull gemma3:4b</code></div><div class="model-recommendation"><strong>Qwen3 · 8B</strong><small>Try this with more available memory for stronger answers</small><code>ollama pull qwen3:8b</code></div></section>
  <section class="settings-card"><h3>YouTube video and playlist sources</h3><p>Individual video links and multiple pasted video URLs work without a YouTube API key. The official YouTube player is used for playback.</p><div class="integration-row"><div class="integration-info"><div class="integration-logo">▶</div><div><strong>YouTube Data API v3</strong><small>Optional public playlist metadata</small></div></div><span class="integration-status ${youtube?'ready':''}">${youtube?'Configured':'Not configured'}</span></div><div class="local-setup-block"><strong>No API key? Keep using the local workflow.</strong><p>Paste multiple individual video links, one per line, when creating a course. Playlist expansion and enriched metadata need the optional official YouTube Data API key.</p><a class="text-link" href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noopener">Optional API setup ↗</a></div><div class="warning-note">YouTube playback still requires an internet connection. Vought does not download or rehost video files and does not scrape undocumented caption endpoints. Import transcripts you are permitted to use.</div></section>
  <section class="settings-card"><h3>Local data and backups</h3><p>Courses, transcripts, notes, study kits and progress are stored in SQLite on this computer.</p><div class="integration-row"><div class="integration-info"><div class="integration-logo">DB</div><div><strong>SQLite database</strong><small>./data/loomlearn.sqlite3</small></div></div><span class="integration-status ready">On this device</span></div><div class="settings-actions"><button class="btn btn-secondary btn-small" data-action="export-backup">↓ Export full backup</button><button class="btn btn-secondary btn-small" data-action="import-backup">↑ Restore backup</button></div><div class="warning-note">Keep a backup before moving or deleting this folder. This edition is a single-user local app; do not expose it directly to the public internet.</div></section>
  <section class="settings-card"><h3>Privacy model</h3><p>No account, analytics SDK, ad tracker, cloud database or hosted AI API is included in this edition.</p><div class="model-recommendation"><strong>What leaves your computer?</strong><small>YouTube playback and optional YouTube metadata requests need internet. Installing a model downloads model files. Ollama prompts remain on the local machine when using the local runtime.</small></div><a class="text-link" href="/privacy.html">Read local privacy details ↗</a></section>
  <section class="settings-card"><h3>Open-source project</h3><p>This edition is MIT-licensed. Modify it, fork it and run your own local learning workspace.</p><div class="settings-actions"><a class="btn btn-secondary btn-small" href="/license.html">Read licence</a><a class="btn btn-secondary btn-small" href="/support.html">Help & troubleshooting</a></div></section>
  </div>`;
}

function openModal(content) { $('#modalContent').innerHTML=content;$('#modalBackdrop').classList.add('open');$('#modalBackdrop').setAttribute('aria-hidden','false');setTimeout(()=>$('#modalContent input, #modalContent textarea')?.focus(),80); }
function closeModal() { $('#modalBackdrop').classList.remove('open');$('#modalBackdrop').setAttribute('aria-hidden','true');$('#modalContent').innerHTML='';state.modalBusy=false; }
function addCourseModal() {
  openModal(`<div class="modal-head"><div><div class="eyebrow">BUILD YOUR LEARNING PATH</div><h2>Create a new course</h2><p>Start with one video, several videos, or a whole playlist. You can add more lessons later.</p></div><button class="modal-close" data-action="close-modal">×</button></div><form id="createCourseForm"><div class="form-field"><label for="courseTitle">Course name *</label><input id="courseTitle" name="title" placeholder="e.g. Complete Python Programming" maxlength="120" required /></div><div class="form-row"><div class="form-field"><label for="courseLevel">Your level</label><select id="courseLevel"><option>Beginner</option><option>Intermediate</option><option>Advanced</option><option>Mixed</option></select></div><div class="form-field"><label for="courseGoal">Learning goal</label><input id="courseGoal" placeholder="What do you want to achieve?" maxlength="300" /></div></div><div class="form-field"><label for="courseSources">YouTube video or playlist URLs</label><textarea id="courseSources" placeholder="Paste one or more YouTube URLs, one per line…\nhttps://www.youtube.com/playlist?list=…\nhttps://youtu.be/…"></textarea><div class="form-hint">Multiple videos and playlists can be combined. Public playlist expansion needs a free YouTube Data API key; individual video links work without one.</div></div><div class="form-field"><label for="courseDescription">Optional context</label><input id="courseDescription" placeholder="e.g. Focus on practical projects and interview prep" maxlength="400" /></div><div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">Cancel</button><button type="button" class="btn btn-secondary" data-action="create-empty-course">Start empty</button><button type="submit" class="btn btn-primary" id="createCourseSubmit">Create course →</button></div><div class="modal-error" id="courseFormError"></div></form>`);
  $('#createCourseForm').addEventListener('submit',e=>{e.preventDefault();submitCourse(false);});
}
async function submitCourse(empty=false) {
  if(state.modalBusy)return;const title=$('#courseTitle')?.value.trim();if(!title){$('#courseFormError').textContent='Please add a course name.';return;}
  const sources=empty?[]:(($('#courseSources')?.value||'').split(/\n|\s*,\s*/).map(x=>x.trim()).filter(Boolean));
  if(!empty&&!sources.length){$('#courseFormError').textContent='Paste at least one YouTube URL, or choose Start empty.';return;}
  state.modalBusy=true;const submit=$('#createCourseSubmit');if(submit){submit.disabled=true;submit.textContent='Building course…';}
  try{const result=await api('/api/courses',{method:'POST',body:{title,level:$('#courseLevel')?.value||'Beginner',goal:$('#courseGoal')?.value||'',description:$('#courseDescription')?.value||'',sources,create_empty:empty}});closeModal();await refreshData();toast('Your course is ready.');openCourse(result.course.id);}
  catch(error){const node=$('#courseFormError');if(node)node.textContent=error.message;else toast(error.message,'error');if(submit){submit.disabled=false;submit.textContent='Create course →';}state.modalBusy=false;}
}
function addLessonModal() {
  const course=state.currentCourse;if(!course)return;
  const chapters=(course.chapters||[]).map(ch=>`<option value="${esc(ch.id)}">${esc(ch.title)}</option>`).join('');
  openModal(`<div class="modal-head"><div><div class="eyebrow">EXPAND YOUR COURSE</div><h2>Add a lesson</h2><p>Create a custom lesson or attach a YouTube video.</p></div><button class="modal-close" data-action="close-modal">×</button></div><form id="addLessonForm"><div class="form-field"><label>Lesson title *</label><input id="newLessonTitle" required placeholder="e.g. Practice: Build a REST API" /></div><div class="form-field"><label>YouTube video URL <span style="font-weight:400;color:#5f685f">(optional)</span></label><input id="newLessonUrl" placeholder="https://youtu.be/..." /></div><div class="form-row"><div class="form-field"><label>Section</label><select id="newLessonChapter">${chapters}<option value="">Create a new section</option></select></div><div class="form-field"><label>New section name</label><input id="newChapterTitle" placeholder="e.g. Practice & projects" /></div></div><div class="modal-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">Cancel</button><button type="submit" class="btn btn-primary">Add lesson →</button></div><div class="modal-error" id="lessonFormError"></div></form>`);
  $('#addLessonForm').addEventListener('submit',async e=>{e.preventDefault();const title=$('#newLessonTitle').value.trim();if(!title)return;try{const result=await api('/api/lessons',{method:'POST',body:{course_id:course.id,title,url:$('#newLessonUrl').value.trim(),chapter_id:$('#newLessonChapter').value,chapter_title:$('#newChapterTitle').value.trim()}});closeModal();state.currentCourse=result.course;state.courses=state.courses.map(c=>c.id===result.course.id?result.course:c);state.activeLessonId=result.lesson_id;state.courseTab='learn';await render();toast('Lesson added.');}catch(err){$('#lessonFormError').textContent=err.message;}});
}
function quickGuide() {openModal(`<div class="modal-head"><div><div class="eyebrow">A BETTER WAY TO LEARN</div><h2>Your learning loop</h2><p>From a saved playlist to knowledge you can recall later.</p></div><button class="modal-close" data-action="close-modal">×</button></div><div class="panel-note"><strong>01 · Collect.</strong> Paste a playlist or video URL. Vought groups videos into sections and lessons.</div><div class="panel-note"><strong>02 · Understand.</strong> Watch in the official YouTube player. Import captions you are allowed to use, then review timestamped segments.</div><div class="panel-note"><strong>03 · Make it yours.</strong> Capture explanations and examples in lesson notes. Generate a study kit with ${state.user?'the configured cloud AI provider':'local Ollama'} or the offline extractive fallback.</div><div class="panel-note"><strong>04 · Remember.</strong> Practise flashcards and answer knowledge checks. Mark lessons complete as you work through the course.</div><div class="modal-actions"><button class="btn btn-primary" data-action="close-modal">Got it</button></div>`);}

async function saveNotes(lessonId) {
  const textarea=$('#lessonNotes');if(!textarea)return;
  const button=$('[data-action="save-notes"]');if(button){button.disabled=true;button.textContent='Saving…';}
  try{await api(`/api/lessons/${lessonId}/notes`,{method:'POST',body:{notes:textarea.value}});const status=$('#noteSaveStatus');if(status)status.textContent=state.user?'Saved just now · synced to cloud':'Saved just now · stored locally';toast('Notes saved.');
    const lesson=getLesson(state.currentCourse,lessonId);if(lesson)lesson.notes=textarea.value;
  }catch(error){toast(error.message,'error');}finally{if(button){button.disabled=false;button.textContent='Save notes';}}
}
async function saveTranscript(lessonId) {
  const textarea=$('#transcriptText');if(!textarea)return;
  const text=textarea.value.trim();if(!text){toast('Paste or upload a transcript first.','error');return;}
  try{const result=await api('/api/import/transcript',{method:'POST',body:{lesson_id:lessonId,text,source:'pasted/uploaded transcript'}});await reloadCurrentCourse();state.courseTab='transcript';toast(`Transcript saved · ${result.segment_count} segments`);}
  catch(error){toast(error.message,'error');}
}
async function uploadTranscriptFile() { const input=$('#transcriptFileInput');input.value='';input.click(); }
async function reloadCurrentCourse() {
  if(!state.currentCourse)return;
  const result=await api(`/api/courses/${state.currentCourse.id}`);state.currentCourse=result.course;state.courses=state.courses.map(c=>c.id===result.course.id?result.course:c);updateSidebar();await render();
}
async function generatePack(lessonId) {
  const btn=$(`[data-action="generate-pack"][data-lesson="${lessonId}"]`);if(btn){btn.disabled=true;btn.textContent='Creating your study kit…';}
  try{const result=await api(`/api/lessons/${lessonId}/study-pack`,{method:'POST',body:{}});await reloadCurrentCourse();state.courseTab='study';await render();toast(result.study_pack.generation_label||'Study kit created.');}
  catch(error){toast(error.message,'error');if(btn){btn.disabled=false;btn.textContent='✦ Generate study kit';}}
}
async function askLocalTutor(form) {
  const lessonId=form.dataset.lesson;
  const field=$('#tutorQuestion',form);
  const error=$('#tutorError',form);
  const question=field.value.trim();
  if(!question)return;
  const history=state.tutorMessages[lessonId]||[];
  history.push({role:'user',content:question});
  state.tutorMessages[lessonId]=history;
  const submit=form.querySelector('button[type="submit"]');
  submit.disabled=true;submit.textContent='Thinking locally…';error.textContent='';
  try {
    const result=await api(`/api/lessons/${lessonId}/ask`,{method:'POST',body:{question,history:history.slice(0,-1)}});
    history.push({role:'assistant',content:result.answer,model:result.model});
    await render();
    const conversation=$('#tutorConversation');if(conversation)conversation.scrollTop=conversation.scrollHeight;
  } catch(err) {
    history.pop();error.textContent=err.message;
    submit.disabled=false;submit.textContent='Ask local model →';
  }
}

async function setComplete(lessonId, completed) {
  try{const result=await api(`/api/lessons/${lessonId}`,{method:'PATCH',body:{completed}});state.currentCourse=result.course;state.courses=state.courses.map(c=>c.id===result.course.id?result.course:c);updateSidebar();await render();toast(completed?'Lesson completed. Nice work!':'Lesson reopened.');}
  catch(error){toast(error.message,'error');}
}
async function saveWatchProgress(input) {
  const duration=Number(input.dataset.duration)||0;const pct=Number(input.value)||0;const seconds=Math.round(duration*pct/100);const label=$('#watchProgressLabel');if(label)label.textContent=`${pct}%`;
  try{const result=await api(`/api/lessons/${input.dataset.lesson}`,{method:'PATCH',body:{progress_seconds:seconds}});state.currentCourse=result.course;state.courses=state.courses.map(c=>c.id===result.course.id?result.course:c);toast(`Watch progress saved · ${pct}%`);}
  catch(error){toast(error.message,'error');}
}
async function deleteCourse() {
  const course=state.currentCourse;if(!course)return;
  openModal(`<div class="modal-head"><div><div class="eyebrow">COURSE MANAGEMENT</div><h2>Delete this course?</h2><p>This permanently removes <strong>${esc(course.title)}</strong>, its lessons, transcripts, notes, study kits, and progress from your learning library.</p></div><button class="modal-close" data-action="close-modal">×</button></div><div class="warning-note">This cannot be undone. Export a backup first if you may want this course later.</div><div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">Keep course</button><button class="btn btn-danger" data-action="confirm-delete-course">Delete permanently</button></div>`);
}
async function renameCourse() {
  const course=state.currentCourse;if(!course)return;
  openModal(`<div class="modal-head"><div><div class="eyebrow">COURSE DETAILS</div><h2>Rename course</h2><p>Give this learning path a clear name.</p></div><button class="modal-close" data-action="close-modal">×</button></div><div class="form-field"><label>Course name</label><input id="renameCourseInput" value="${esc(course.title)}" maxlength="120" /></div><div class="modal-actions"><button class="btn btn-secondary" data-action="close-modal">Cancel</button><button class="btn btn-primary" data-action="confirm-rename">Save changes</button></div><div class="modal-error" id="renameError"></div>`);
}
async function confirmRename() {const title=$('#renameCourseInput').value.trim();if(!title){$('#renameError').textContent='Enter a course name.';return;}try{const result=await api(`/api/courses/${state.currentCourse.id}`,{method:'PATCH',body:{title}});state.currentCourse=result.course;state.courses=state.courses.map(c=>c.id===result.course.id?result.course:c);updateSidebar();closeModal();$('#breadcrumbCurrent').textContent=title;render();toast('Course renamed.');}catch(err){$('#renameError').textContent=err.message;}}
async function confirmDeleteCourse(){try{await api(`/api/courses/${state.currentCourse.id}`,{method:'DELETE'});state.currentCourse=null;await refreshData();closeModal();setView('courses');toast('Course deleted.');}catch(err){toast(err.message,'error');}}
function exportBackup(){api('/api/export').then(data=>{const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`loomlearn-backup-${new Date().toISOString().slice(0,10)}.json`;a.click();URL.revokeObjectURL(url);toast('Backup exported.');}).catch(e=>toast(e.message,'error'));}
function importBackupSelect(){const input=$('#backupFileInput');input.value='';input.click();}
async function handleBackupFile(file){try{const data=JSON.parse(await file.text());const result=await api('/api/import-backup',{method:'POST',body:data});await refreshData();setView('courses');toast(`${result.courses_imported} courses imported.`);}catch(err){toast(err.message,'error');}}
function openTimestamp(seconds) {
  const frame=$('.video-frame iframe');if(!frame)return;
  const lesson=getCurrentLesson();if(!lesson?.video_id)return;
  frame.src=`https://www.youtube.com/embed/${encodeURIComponent(lesson.video_id)}?playsinline=1&rel=0&start=${Math.floor(seconds)}`;
}
function changeLesson(direction) {
  const list=getAllLessons(state.currentCourse);const index=list.findIndex(l=>l.id===state.activeLessonId);const next=list[index+direction];if(next){state.activeLessonId=next.id;state.courseTab='learn';state.quizAnswers={};render();}
}
function flipPackCard(id){state.flippedPackCard=state.flippedPackCard===id?null:id;render();}
function renderSearchResults(results,query){const target=$('#searchResults');if(!query){target.classList.remove('show');return;}target.innerHTML=results.length?results.map(r=>`<button class="search-result" data-open-course="${esc(r.course_id)}" data-open-lesson="${esc(r.lesson_id)}"><span class="search-result-icon">⌕</span><span><strong>${esc(r.lesson_title)}</strong><small>${esc(r.course_title)} · ${esc(r.chapter_title)}</small></span></button>`).join(''):'<div class="search-empty">No matching lessons, notes, or transcripts.</div>';target.classList.add('show');}
function closeMobileNav(){$('#sidebar').classList.remove('open');$('#mobileScrim').classList.remove('show');}
function openMobileNav(){$('#sidebar').classList.add('open');$('#mobileScrim').classList.add('show');}

// Central interaction router keeps dynamically rendered controls functional.
document.addEventListener('click',async event=>{
  const viewLink=event.target.closest('[data-view]');if(viewLink){setView(viewLink.dataset.view);return;}
  const nav=event.target.closest('[data-nav]');if(nav){setView(nav.dataset.nav);return;}
  const open=event.target.closest('[data-open-course]');if(open){const courseId=open.dataset.openCourse;const lessonId=open.dataset.openLesson||null;await refreshData();openCourse(courseId,lessonId);return;}
  const select=event.target.closest('[data-select-lesson]');if(select){state.activeLessonId=select.dataset.selectLesson;state.courseTab='learn';state.quizAnswers={};render();return;}
  const tab=event.target.closest('[data-tab]');if(tab){state.courseTab=tab.dataset.tab;render();return;}
  const actionEl=event.target.closest('[data-action]');if(!actionEl)return;
  const action=actionEl.dataset.action;
  if(action==='add-course')addCourseModal();
  else if(action==='quick-guide')quickGuide();
  else if(action==='close-modal')closeModal();
  else if(action==='sign-out'){if(confirm('Sign out of Vought?')){await fetch('/api/auth/logout',{method:'POST'});location.href='/login.html';}}
  else if(action==='delete-account'){const email=prompt('Type your account email to permanently delete your account:');if(email){try{await api('/api/account',{method:'DELETE',body:{confirm:email}});location.href='/login.html';}catch(e){toast(e.message,'error');}}}
  else if(action==='create-empty-course')submitCourse(true);
  else if(action==='add-lesson')addLessonModal();
  else if(action==='save-notes')saveNotes(actionEl.dataset.lesson);
  else if(action==='save-transcript')saveTranscript(actionEl.dataset.lesson);
  else if(action==='upload-transcript')uploadTranscriptFile();
  else if(action==='generate-pack')generatePack(actionEl.dataset.lesson);
  else if(action==='flip-pack-card')flipPackCard(actionEl.dataset.card);
  else if(action==='answer-quiz'){const q=Number(actionEl.dataset.q);state.quizAnswers[q]=Number(actionEl.dataset.a);render();}
  else if(action==='flip-review'){state.reviewFlipped=!state.reviewFlipped;render();}
  else if(action==='review-prev'){state.reviewIndex=Math.max(0,state.reviewIndex-1);state.reviewFlipped=false;render();}
  else if(action==='review-next'){state.reviewIndex=(state.reviewIndex+1)%state.reviewCards.length;state.reviewFlipped=false;render();}
  else if(action==='previous-lesson')changeLesson(-1);
  else if(action==='next-lesson')changeLesson(1);
  else if(action==='delete-course')deleteCourse();
  else if(action==='confirm-delete-course')confirmDeleteCourse();
  else if(action==='rename-course')renameCourse();
  else if(action==='confirm-rename')confirmRename();
  else if(action==='export-backup')exportBackup();
  else if(action==='import-backup')importBackupSelect();
  else if(action==='retry')render();
  else if(action==='refresh-settings'){await render();toast('Local runtime status checked.');}
  else if(action==='save-ollama-model'){try{const model=$('#ollamaModelSelect')?.value||'';await api('/api/settings/ollama',{method:'POST',body:{model}});await render();toast('Local model preference saved.');}catch(e){toast(e.message,'error');}}
});
document.addEventListener('click',event=>{
  const prompt=event.target.closest('[data-tutor-prompt]');
  if(prompt){const field=$('#tutorQuestion');if(field){field.value=prompt.dataset.tutorPrompt;field.focus();}}
});
document.addEventListener('submit',async event=>{
  if(event.target?.id==='tutorForm'){event.preventDefault();await askLocalTutor(event.target);}
});

document.addEventListener('change',async event=>{
  const el=event.target;
  if(el.matches('[data-action="toggle-complete"]'))setComplete(el.dataset.lesson,el.checked);
  if(el.id==='watchProgress')saveWatchProgress(el);
  if(el.id==='transcriptFileInput'){}
});
document.addEventListener('click',event=>{const seek=event.target.closest('[data-seek]');if(seek)openTimestamp(Number(seek.dataset.seek));});
$('#transcriptFileInput').addEventListener('change',async event=>{const file=event.target.files?.[0];if(!file)return;const text=await file.text();const area=$('#transcriptText');if(area){area.value=text;toast(`${file.name} loaded. Save the transcript to import it.`);}else toast('Open a lesson Transcript tab before uploading.','error');});
$('#backupFileInput').addEventListener('change',event=>{const file=event.target.files?.[0];if(file)handleBackupFile(file);});
$('#menuToggle').addEventListener('click',openMobileNav);$('#closeSidebar').addEventListener('click',closeMobileNav);$('#mobileScrim').addEventListener('click',closeMobileNav);
$('#modalBackdrop').addEventListener('click',event=>{if(event.target.id==='modalBackdrop')closeModal();});
$('#globalSearch').addEventListener('input',event=>{const query=event.target.value.trim();clearTimeout(state.searchTimer);if(!query){renderSearchResults([],query);return;}state.searchTimer=setTimeout(async()=>{try{const data=await api(`/api/search?q=${encodeURIComponent(query)}`);renderSearchResults(data.results||[],query);}catch(e){renderSearchResults([],query);}},180);});
$('#globalSearch').addEventListener('keydown',event=>{if(event.key==='Escape'){event.target.value='';renderSearchResults([],'');event.target.blur();}if(event.key==='Enter'){const first=$('#searchResults [data-open-course]');if(first)first.click();}});
document.addEventListener('click',event=>{if(!event.target.closest('.search-wrap'))$('#searchResults').classList.remove('show');});
document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();$('#globalSearch').focus();}if(event.key==='Escape'){closeModal();closeMobileNav();}if((event.key==='Enter'||event.key===' ')&&!event.target.closest('button,a,input,textarea,select')){const target=event.target.closest('[role="link"][data-open-course]');if(target){event.preventDefault();target.click();}}});
$('#quickHelp').addEventListener('click',quickGuide);

(async()=>{try{await refreshData();await render();}catch(error){$('#pageContainer').innerHTML=`<div class="empty-card"><h4>Could not connect to Vought</h4><p>${esc(error.message)} Check that the local server is running, then refresh.</p></div>`;}})();
