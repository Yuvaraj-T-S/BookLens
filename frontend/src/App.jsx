import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Cropper from 'react-easy-crop';

const BRANCHES = [
  'Computer Science and Engineering',
  'Artificial Intelligence and Machine Learning',
  'Information Science and Engineering',
  'Electronics and Communication Engineering',
  'Electrical and Electronics Engineering',
  'Mechanical Engineering', 'Civil Engineering', 'Other',
];
const SUBJECTS = ['Machine Learning', 'Artificial Intelligence', 'Data Structures and Algorithms', 'Operating Systems', 'Computer Networks', 'Database Management Systems', 'Mathematics', 'Physics', 'Mechanical Engineering', 'Civil Engineering'];

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

async function api(path, options = {}) {
  const url = API_BASE_URL ? API_BASE_URL + path : path;
  const response = await fetch(url, { credentials: 'include', ...options });
  const payload = response.status === 204 ? {} : await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
}

const initials = (name = '') => name.trim().slice(0, 1).toUpperCase() || 'B';
const prettyDate = (value) => value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—';

function Icon({ name, size = 18 }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true };
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 0 4 22z"/><path d="M4 5.5v14A2.5 2.5 0 0 1 6.5 17H20"/></>,
    plus: <><path d="M12 5v14M5 12h14"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4.5 4.5"/></>,
    logout: <><path d="M10 17l5-5-5-5M15 12H3"/><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/></>,
    camera: <><path d="M14 4h-4L8 7H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/><circle cx="12" cy="13" r="3.5"/></>,
    edit: <><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4z"/></>,
    trash: <><path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6m4 4v6m6-6v6"/></>,
    filter: <><path d="M4 6h16M7 12h10m-7 6h4"/></>,
    arrow: <><path d="M5 12h14m-6-6 6 6-6 6"/></>,
    close: <><path d="m6 6 12 12M18 6 6 18"/></>,
    check: <><path d="m5 12 4 4L19 6"/></>,
    sparkle: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="m19 16 .9 2.1L22 19l-2.1.9L19 22l-.9-2.1L16 19l2.1-.9z"/></>,
  };
  return <svg {...common}>{paths[name] || paths.book}</svg>;
}

function App() {
  const [user, setUser] = useState(null);
  const [loadingSession, setLoadingSession] = useState(true);
  const [view, setView] = useState('dashboard');
  const [error, setError] = useState('');

  useEffect(() => {
    api('/api/auth/me').then((result) => setUser({ id: result.user.user_id, username: result.user.username, role: result.user.role })).catch(() => {}).finally(() => setLoadingSession(false));
  }, []);

  async function signIn(username, password) {
    setError('');
    const result = await api('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) });
    setUser(result.user);
    setView('dashboard');
  }

  async function signOut() {
    try { await api('/api/auth/logout', { method: 'POST' }); } finally { setUser(null); setView('dashboard'); }
  }

  if (loadingSession) return <div className="loading-screen"><span className="spinner"/>Loading BookLens</div>;
  if (!user) return <Login onSignIn={signIn} />;
  const admin = user.role === 'admin';
  const nav = admin ? [
    { id: 'dashboard', label: 'Overview', icon: 'grid' },
    { id: 'scan', label: 'Add a book', icon: 'plus' },
    { id: 'manage', label: 'Manage books', icon: 'book' },
  ] : [{ id: 'browse', label: 'Browse books', icon: 'book' }];

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#home" onClick={(event) => { event.preventDefault(); setView(admin ? 'dashboard' : 'browse'); }}><span className="brand-mark"><Icon name="book" size={21}/></span><span>booklens<span className="brand-dot">.</span><small>ACADEMIC RESOURCES</small></span></a>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="side-nav">{nav.map((item) => <button key={item.id} onClick={() => { setError(''); setView(item.id); }} className={view === item.id ? 'nav-item active' : 'nav-item'}><Icon name={item.icon}/>{item.label}{item.id === 'scan' && <span className="nav-plus">+</span>}</button>)}</nav>
      <div className="side-bottom"><div className="help-card"><span className="help-icon"><Icon name="sparkle" size={17}/></span><b>{admin ? 'Keep knowledge moving.' : 'Find your next idea.'}</b><p>{admin ? 'A well organized shelf makes a big difference.' : 'Your next great read is waiting.'}</p></div><button className="nav-item logout" onClick={signOut}><Icon name="logout"/>Sign out</button><div className="profile-row"><span className="avatar">{initials(user.username)}</span><span className="profile-text"><b>{user.username}</b><small>{admin ? 'Administrator' : 'Student'}</small></span><span className="online-dot"/></div></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div className="breadcrumb">{admin ? 'ADMIN WORKSPACE' : 'STUDENT CATALOG'} <span>/</span> <b>{(nav.find((item) => item.id === view)?.label || 'Overview').toUpperCase()}</b></div><div className="topbar-date">{new Date().toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}<span className="topbar-avatar">{initials(user.username)}</span></div></header>
      <div className="page-content">{error && <div className="toast-error">{error}<button onClick={() => setError('')}><Icon name="close" size={15}/></button></div>}
        {admin && view === 'dashboard' && <AdminDashboard onAdd={() => setView('scan')} onManage={() => setView('manage')} />}
        {admin && view === 'scan' && <AddBook onSaved={() => setView('manage')} onError={setError} />}
        {admin && view === 'manage' && <ManageBooks onError={setError} />}
        {!admin && <StudentHome onError={setError} />}
      </div>
    </main>
  </div>;
}

function Login({ onSignIn }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    try { await onSignIn(username.trim(), password); } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <div className="login-page"><div className="login-art"><div className="login-art-glow"/><div className="art-caption"><span>THE CAMPUS COLLECTION</span><h2>Good ideas<br/>live on.</h2><p>A home for the books that move your thinking forward.</p><div className="art-lines"><i/><i/><i/></div></div><div className="book-stack"><div className="stack-book stack-one"><span>THINKING<br/>IN SYSTEMS</span><small>DONELLA MEADOWS</small></div><div className="stack-book stack-two"><span>THE<br/>DESIGN<br/>OF EVERYDAY<br/>THINGS</span><small>DON NORMAN</small></div><div className="stack-book stack-three"><span>THE<br/>COMPUTER<br/>BOOK</span><small>SIMON SINGH</small></div></div><div className="art-footer">A RESOURCE FOR EVERY CURIOSITY <span>BOOKLENS · EST. 2024</span></div></div><div className="login-panel"><a className="brand login-brand"><span className="brand-mark"><Icon name="book" size={21}/></span><span>booklens<span className="brand-dot">.</span><small>ACADEMIC RESOURCES</small></span></a><div className="login-form-wrap"><span className="eyebrow">WELCOME BACK</span><h1>Your next chapter<br/>starts here.</h1><p className="login-lead">Sign in to explore the campus collection.</p><form onSubmit={submit} className="login-form"><label>Username<input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Enter your username" required/></label><label>Password<input autoComplete="current-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" required/></label>{error && <div className="form-error">{error}</div>}<button className="button button-primary login-button" disabled={busy}>{busy ? <><span className="button-spinner"/>Signing in</> : <>Sign in <Icon name="arrow" size={17}/></>}</button></form><div className="login-hint"><span className="hint-icon"><Icon name="sparkle" size={16}/></span><span>Account access is provided by your campus administrator.</span></div></div><div className="login-bottom">A QUIETER WAY TO FIND WHAT YOU NEED <span>© BOOKLENS</span></div></div></div>;
}

function PageHeading({ eyebrow, title, description, action }) {
  return <div className="page-heading"><div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>;
}

function StatCard({ label, value, note, tone, icon }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}><Icon name={icon}/></div><span className="stat-label">{label}</span><strong>{value}</strong><span className="stat-note">{note}</span></div>;
}

function AdminDashboard({ onAdd, onManage }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  useEffect(() => { api('/api/admin/dashboard').then(setData).catch((err) => setError(err.message)); }, [refresh]);
  const recent = data?.recently_added || [];
  return <><PageHeading eyebrow="YOUR COLLECTION, AT A GLANCE" title="Good morning." description="Here's what's happening across your collection today." action={<button className="button button-primary" onClick={onAdd}><Icon name="plus" size={17}/> Add a book</button>}/>{error && <div className="inline-error">{error} <button onClick={() => setRefresh((n) => n + 1)}>Retry</button></div>}<section className="stats-grid"><StatCard label="TOTAL BOOKS" value={data?.total ?? '—'} note="In your collection" tone="sage" icon="book"/><StatCard label="AVAILABLE NOW" value={data?.available ?? '—'} note="Ready to discover" tone="green" icon="check"/><StatCard label="CURRENTLY OUT" value={data?.unavailable ?? '—'} note="Not available right now" tone="amber" icon="filter"/></section><section className="section-block"><div className="section-heading"><div><span className="eyebrow">YOUR COLLECTION</span><h2>Recently added</h2></div><button className="text-link" onClick={onManage}>View all books <Icon name="arrow" size={16}/></button></div><div className="recent-grid">{recent.length ? recent.map((book) => <BookCard key={book.id} book={book} compact/>) : <EmptyPanel title="Your shelves are ready." text="The books you add will appear here." action={<button className="button button-secondary" onClick={onAdd}>Add your first book <Icon name="arrow" size={16}/></button>}/>}</div></section><div className="dashboard-footer"><span><span className="online-dot"/> All systems operational</span><span>Updated just now <button aria-label="Refresh dashboard" onClick={() => setRefresh((n) => n + 1)}>↻</button></span></div></>;
}

function BookCard({ book, compact = false, onSelect, action }) {
  return <article className={`book-card ${compact ? 'compact' : ''}`} onClick={onSelect} role={onSelect ? 'button' : undefined} tabIndex={onSelect ? 0 : undefined} onKeyDown={onSelect ? (event) => { if (event.key === 'Enter') onSelect(); } : undefined}><div className="book-cover">{book.cover_url ? <img src={book.cover_url} alt={`Cover of ${book.title}`} loading="lazy"/> : <div className="cover-fallback"><span>{initials(book.title)}</span></div>}<span className={book.availability ? 'availability-pill available' : 'availability-pill unavailable'}><i/>{book.availability ? 'Available' : 'Unavailable'}</span>{action && <div className="card-actions" onClick={(event) => event.stopPropagation()}>{action}</div>}</div><div className="book-card-info"><span className="book-subject">{book.subject || book.branch}</span><h3>{book.title}</h3><p>{book.author || 'Author not listed'}</p><div className="book-card-meta">{book.branch}<span>·</span>{prettyDate(book.created_at)}</div></div></article>;
}

function EmptyPanel({ title, text, action }) {
  return <div className="empty-panel"><span className="empty-icon"><Icon name="book" size={23}/></span><b>{title}</b><p>{text}</p>{action}</div>;
}

function FormFields({ values, setValues }) {
  const update = (key, value) => setValues((current) => ({ ...current, [key]: value }));
  return <div className="metadata-fields"><label>Book title <span className="required-mark">*</span><input name="title" value={values.title} onChange={(e) => update('title', e.target.value)} placeholder="e.g. Hands-On Machine Learning" required maxLength={300}/></label><label>Author <span className="optional-label">OPTIONAL</span><input name="author" value={values.author} onChange={(e) => update('author', e.target.value)} placeholder="Author name" maxLength={200}/></label><div className="field-pair"><label>Engineering branch <span className="required-mark">*</span><select name="branch" value={values.branch} onChange={(e) => update('branch', e.target.value)} required><option value="">Select a branch</option>{BRANCHES.map((branch) => <option key={branch}>{branch}</option>)}</select></label><label>Subject <span className="required-mark">*</span><input name="subject" list="booklens-subjects" value={values.subject} onChange={(e) => update('subject', e.target.value)} placeholder="Select or enter a subject" required maxLength={160}/><datalist id="booklens-subjects">{SUBJECTS.map((subject) => <option key={subject} value={subject}/>)}</datalist></label></div><label className="availability-control"><span><b>Available to students</b><small>Students can see if this title is currently available.</small></span><button type="button" className={values.availability ? 'toggle on' : 'toggle'} onClick={() => update('availability', !values.availability)} aria-pressed={values.availability}><i/></button></label></div>;
}

function fileFromBlob(blob, name = 'book-cover.jpg') { return new File([blob], name, { type: blob.type || 'image/jpeg' }); }

async function cropBlob(imageSrc, pixels) {
  const image = new Image(); image.src = imageSrc;
  await new Promise((resolve, reject) => { image.onload = resolve; image.onerror = reject; });
  const canvas = document.createElement('canvas');
  canvas.width = pixels.width; canvas.height = pixels.height;
  canvas.getContext('2d').drawImage(image, pixels.x, pixels.y, pixels.width, pixels.height, 0, 0, pixels.width, pixels.height);
  return new Promise((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error('Could not create crop')), 'image/jpeg', 0.94));
}

function AddBook({ onSaved, onError }) {
  const [selected, setSelected] = useState(null);
  const [preview, setPreview] = useState('');
  const [values, setValues] = useState({ title: '', author: '', branch: '', subject: '', availability: true });
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState('empty');
  const [cropOpen, setCropOpen] = useState(false);
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [cropPixels, setCropPixels] = useState(null);
  const [ocrText, setOcrText] = useState([]);
  const [ocrWarning, setOcrWarning] = useState('');
  const [prediction, setPrediction] = useState(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const onCropComplete = useCallback((_area, pixels) => setCropPixels(pixels), []);

  async function scan(file) {
    if (!file) return;
    setPrediction(null);
    setValues((current) => ({ ...current, branch: '', subject: '' }));
    setBusy(true); setStage('scanning'); setOcrWarning(''); onError('');
    try {
      const body = new FormData(); body.append('image', file);
      const result = await api('/api/admin/books/scan', { method: 'POST', body });
      const blob = await (await fetch(`data:${result.mime_type};base64,${result.image}`)).blob();
      const processed = fileFromBlob(blob);
      setSelected(processed); setPreview(URL.createObjectURL(processed));
      const suggestion = result.prediction || null;
      setPrediction(suggestion);
      setValues((current) => ({ ...current, title: result.metadata.title || '', author: result.metadata.author || '', ...(suggestion?.status === 'suggested' ? { subject: suggestion.predicted_subject || '', branch: suggestion.predicted_branch || '' } : {}) }));
      setOcrText(result.metadata.text || []); setOcrWarning(result.warning || ''); setStage('ready');
    } catch (err) { onError(err.message); setStage('empty'); }
    finally { setBusy(false); }
  }

  async function save(event) {
    event.preventDefault();
    if (!selected) { onError('Capture or upload a cover image before saving.'); return; }
    setBusy(true); onError('');
    try {
      const body = new FormData(); Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      body.append('cover', selected);
      await api('/api/admin/books', { method: 'POST', body });
      onSaved();
    } catch (err) { onError(err.message); }
    finally { setBusy(false); }
  }

  async function applyCrop() {
    if (!preview || !cropPixels) return;
    setBusy(true); setCropOpen(false);
    try { const blob = await cropBlob(preview, cropPixels); await scan(fileFromBlob(blob)); }
    catch (err) { onError(err.message); setBusy(false); }
  }

  useEffect(() => () => { if (preview.startsWith('blob:')) URL.revokeObjectURL(preview); }, [preview]);

  return <><PageHeading eyebrow="GROW THE COLLECTION" title="Add a book." description="Capture a cover, verify the details, and make it easy to find."/><div className="add-layout"><section className="form-panel"><div className="panel-heading"><span className="step-number">01</span><div><h2>Scan a cover</h2><p>Use a clear, front-facing photo for the best results.</p></div><span className="panel-step">IMAGE & OCR</span></div><div className="scanner-stage">{preview ? <div className="scan-preview"><img src={preview} alt="Processed book cover preview"/><div className="scan-preview-badge"><Icon name="check" size={15}/> Cover processed</div><button className="crop-button" onClick={() => { setCrop({ x: 0, y: 0 }); setZoom(1); setCropOpen(true); }}><Icon name="filter" size={15}/> Adjust crop</button></div> : <div className="camera-empty"><div className="camera-illustration"><div className="camera-lens"/><span className="camera-spark">✦</span></div><b>{stage === 'scanning' ? 'Reading your cover…' : 'Your cover preview will appear here'}</b><p>{stage === 'scanning' ? 'Detecting edges and extracting text.' : 'Get a clear shot of the full front cover.'}</p>{stage === 'scanning' && <span className="spinner"/>}</div>}</div><div className="scan-actions"><label className="button button-secondary upload-button"><Icon name="book" size={16}/> Upload image<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => scan(event.target.files?.[0])}/></label><button type="button" className="button button-outline" onClick={() => setCameraOpen(true)}><Icon name="camera" size={16}/> Use camera</button>{preview && <button className="scan-again" onClick={() => { setPreview(''); setSelected(null); setStage('empty'); }}>Retake</button>}</div><div className="panel-divider"/><div className="ocr-note"><span><Icon name="sparkle" size={16}/></span><p>{ocrWarning ? <><b>OCR needs attention.</b><br/>{ocrWarning}</> : <><b>Text recognition is a starting point.</b><br/>Review and correct the details before saving.</>}</p></div></section><form className="form-panel metadata-panel" onSubmit={save}><div className="panel-heading"><span className="step-number">02</span><div><h2>Book details</h2><p>Confirm the information for your collection.</p></div><span className="panel-step">{stage === 'ready' ? 'READY TO REVIEW' : 'METADATA'}</span></div>{ocrText.length > 0 && <div className="ocr-result"><span><Icon name="sparkle" size={15}/></span><div><b>Text picked up from the cover</b><small>{ocrText.slice(0, 5).join(' · ')}</small></div></div>}{prediction && <div className="ocr-result"><span><Icon name="sparkle" size={15}/></span><div><b>{prediction.status === 'suggested' ? 'ML suggestion — verify before saving' : 'Choose a subject manually'}</b><small>{prediction.status === 'suggested' ? `Predicted subject: ${prediction.predicted_subject} · branch: ${prediction.predicted_branch}. The score margin is a heuristic, not a probability.` : 'The model is unavailable or the title/author evidence is insufficient. Select the subject and branch yourself.'}</small></div></div>}<FormFields values={values} setValues={setValues}/><div className="save-row"><span><i className="required-mark">*</i> Required fields</span><button className="button button-primary" disabled={busy || !selected}>{busy ? <><span className="button-spinner"/>Saving</> : <>Save book <Icon name="arrow" size={17}/></>}</button></div></form></div>{cameraOpen && <CameraDialog onClose={() => setCameraOpen(false)} onCapture={(file) => { setCameraOpen(false); scan(file); }}/ >}{cropOpen && <div className="modal-backdrop"><div className="crop-modal"><div className="modal-heading"><div><span className="eyebrow">FINE TUNE</span><h2>Adjust the cover crop</h2></div><button className="icon-button" onClick={() => setCropOpen(false)} aria-label="Close"><Icon name="close"/></button></div><div className="crop-area"><Cropper image={preview} crop={crop} zoom={zoom} aspect={0.72} onCropChange={setCrop} onZoomChange={setZoom} onCropComplete={onCropComplete} objectFit="contain"/></div><label className="zoom-control">Zoom <input type="range" min="1" max="3" step="0.05" value={zoom} onChange={(event) => setZoom(Number(event.target.value))}/></label><div className="modal-actions"><button className="button button-outline" onClick={() => setCropOpen(false)}>Cancel</button><button className="button button-primary" onClick={applyCrop} disabled={busy}>Use this crop <Icon name="check" size={17}/></button></div></div></div>}</>;
}

function CameraDialog({ onClose, onCapture }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let mounted = true;
    if (!navigator.mediaDevices?.getUserMedia) { setError('This browser does not provide camera access. Close this and upload an image instead.'); return undefined; }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      .then((stream) => { if (!mounted) { stream.getTracks().forEach((track) => track.stop()); return; } streamRef.current = stream; videoRef.current.srcObject = stream; return videoRef.current.play(); })
      .then(() => mounted && setReady(true))
      .catch(() => mounted && setError('Camera access is unavailable. Allow camera access in your browser settings, or close this and upload an image.'));
    return () => { mounted = false; streamRef.current?.getTracks().forEach((track) => track.stop()); };
  }, []);
  async function capture() {
    const video = videoRef.current;
    if (!video?.videoWidth) return;
    const canvas = document.createElement('canvas'); canvas.width = video.videoWidth; canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    canvas.toBlob((blob) => { if (blob) onCapture(fileFromBlob(blob, 'camera-cover.jpg')); }, 'image/jpeg', 0.94);
  }
  return <div className="modal-backdrop"><div className="camera-modal"><div className="modal-heading"><div><span className="eyebrow">COVER CAPTURE</span><h2>Frame the front cover</h2></div><button className="icon-button" onClick={onClose}><Icon name="close"/></button></div><div className="live-camera"><video ref={videoRef} playsInline muted/><div className="camera-frame"/>{!ready && !error && <div className="camera-loading"><span className="spinner"/>Starting camera…</div>}</div>{error && <p className="camera-error">{error}</p>}<div className="modal-actions"><button className="button button-outline" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={!ready} onClick={capture}><Icon name="camera" size={17}/> Capture cover</button></div></div></div>;
}

function ManageBooks({ onError }) {
  const [books, setBooks] = useState([]);
  const [search, setSearch] = useState('');
  const [branch, setBranch] = useState('');
  const [availability, setAvailability] = useState('');
  const [editing, setEditing] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => { setLoading(true); api('/api/admin/books').then((r) => setBooks(r.books)).catch((err) => onError(err.message)).finally(() => setLoading(false)); }, [refresh]);
  const filtered = useMemo(() => books.filter((book) => (!branch || book.branch === branch) && (availability === '' || String(book.availability) === availability) && (!search || `${book.title} ${book.author || ''} ${book.subject}`.toLowerCase().includes(search.toLowerCase()))), [books, branch, availability, search]);

  async function toggle(book) {
    try { await api(`/api/admin/books/${book.id}/availability`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ availability: !book.availability }) }); setRefresh((n) => n + 1); }
    catch (err) { onError(err.message); }
  }
  async function remove(book) {
    if (!window.confirm(`Permanently delete “${book.title}” and its cover image?`)) return;
    try { await api(`/api/admin/books/${book.id}`, { method: 'DELETE' }); setRefresh((n) => n + 1); }
    catch (err) { onError(err.message); }
  }
  async function saveEdit(event) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    if (!body.get('cover')?.size) body.delete('cover');
    try { await api(`/api/admin/books/${editing.id}`, { method: 'PUT', body }); setEditing(null); setRefresh((n) => n + 1); }
    catch (err) { onError(err.message); }
  }
  return <><PageHeading eyebrow="THE FULL COLLECTION" title="Manage books." description="Keep your catalogue current and easy to navigate." action={<span className="count-chip">{books.length} {books.length === 1 ? 'TITLE' : 'TITLES'}</span>}/><div className="filter-bar"><div className="search-box"><Icon name="search" size={18}/><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by title, author, subject..."/></div><div className="filter-select"><Icon name="filter" size={16}/><select value={branch} onChange={(e) => setBranch(e.target.value)}><option value="">All branches</option>{BRANCHES.map((item) => <option key={item}>{item}</option>)}</select></div><div className="filter-select"><select value={availability} onChange={(e) => setAvailability(e.target.value)}><option value="">Any availability</option><option value="true">Available</option><option value="false">Unavailable</option></select></div></div>{loading ? <div className="loading-block"><span className="spinner"/>Loading your collection</div> : filtered.length ? <div className="manage-grid">{filtered.map((book) => <BookCard key={book.id} book={book} action={<><button className="card-icon-button" title="Edit book" onClick={() => setEditing(book)}><Icon name="edit" size={15}/></button><button className="card-icon-button danger" title="Delete book" onClick={() => remove(book)}><Icon name="trash" size={15}/></button></>}/>)}</div> : <EmptyPanel title={books.length ? 'No matching books.' : 'Your collection is waiting.'} text={books.length ? 'Try a different search or filter.' : 'Add your first cover scan to get started.'}/ >}{editing && <EditModal book={editing} onClose={() => setEditing(null)} onSubmit={saveEdit}/>}</>;
}

function EditModal({ book, onClose, onSubmit }) {
  const [values, setValues] = useState({ title: book.title, author: book.author || '', branch: book.branch, subject: book.subject, availability: Boolean(book.availability) });
  return <div className="modal-backdrop"><form className="edit-modal" onSubmit={onSubmit}><div className="modal-heading"><div><span className="eyebrow">UPDATE CATALOGUE</span><h2>Edit book</h2></div><button type="button" className="icon-button" onClick={onClose}><Icon name="close"/></button></div><div className="edit-cover-row">{book.cover_url && <img src={book.cover_url} alt="Current cover"/>}<label className="button button-outline upload-button">Replace cover<input name="cover" type="file" accept="image/jpeg,image/png,image/webp"/></label></div><input type="hidden" name="availability" value={values.availability}/><FormFields values={values} setValues={setValues}/><div className="modal-actions"><button type="button" className="button button-outline" onClick={onClose}>Cancel</button><button className="button button-primary">Save changes <Icon name="check" size={17}/></button></div></form></div>;
}

function StudentHome({ onError }) {
  const [books, setBooks] = useState([]);
  const [branches, setBranches] = useState(BRANCHES);
  const [selectedBranch, setSelectedBranch] = useState('');
  const [subject, setSubject] = useState('');
  const [search, setSearch] = useState('');
  const [selectedBook, setSelectedBook] = useState(null);
  const [loading, setLoading] = useState(true);
  const subjects = useMemo(() => [...new Set(books.filter((book) => !selectedBranch || book.branch === selectedBranch).map((book) => book.subject))].sort(), [books, selectedBranch]);
  useEffect(() => { api('/api/branches').then((r) => setBranches(r.branches)).catch(() => {}); }, []);
  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams(); if (selectedBranch) params.set('branch', selectedBranch); if (subject) params.set('subject', subject); if (search.trim()) params.set('search', search.trim());
    api(`/api/books?${params}`).then((r) => setBooks(r.books)).catch((err) => onError(err.message)).finally(() => setLoading(false));
  }, [selectedBranch, subject, search]);
  function changeBranch(value) { setSelectedBranch(value); setSubject(''); }
  const availableCount = books.filter((book) => book.availability).length;
  return <><div className="student-hero"><div className="hero-copy"><span className="eyebrow">THE CAMPUS COLLECTION</span><h1>Find a little<br/>inspiration.</h1><p>Browse the books in your academic community.<br/>Something good is always within reach.</p><div className="hero-count"><span className="hero-count-icon"><Icon name="book" size={17}/></span><b>{books.length}</b> {books.length === 1 ? 'book' : 'books'} in the collection <span className="hero-separator">·</span><span className="online-dot"/>{availableCount} available</div></div><div className="hero-art"><span className="hero-orbit orbit-one"/><span className="hero-orbit orbit-two"/><div className="hero-book hero-book-a"><b>THE<br/>ART OF<br/>NOTICING</b><small>ROB WALKER</small></div><div className="hero-book hero-book-b"><b>HOW TO<br/>DO NOTHING</b><small>JENNY ODELL</small></div><div className="hero-book hero-book-c"><b>WAYS OF<br/>SEEING</b><small>JOHN BERGER</small></div><span className="hero-star star-one">✳</span><span className="hero-star star-two">✦</span></div></div><div className="student-toolbar"><div><span className="eyebrow">BROWSE THE SHELVES</span><h2>Explore books</h2></div><div className="student-search"><Icon name="search" size={18}/><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Title, author or subject"/><kbd>⌕</kbd></div></div><div className="browse-filters"><div className="branch-chips"><button className={!selectedBranch ? 'branch-chip active' : 'branch-chip'} onClick={() => changeBranch('')}>All branches</button>{branches.map((item) => <button key={item} className={selectedBranch === item ? 'branch-chip active' : 'branch-chip'} onClick={() => changeBranch(item)}>{item}</button>)}</div>{subjects.length > 0 && <label className="subject-filter"><span>SUBJECT</span><select value={subject} onChange={(e) => setSubject(e.target.value)}><option value="">All subjects</option>{subjects.map((item) => <option key={item}>{item}</option>)}</select></label>}</div>{loading ? <div className="loading-block"><span className="spinner"/>Finding books</div> : books.length ? <div className="student-book-grid">{books.map((book) => <BookCard key={book.id} book={book} onSelect={() => setSelectedBook(book)}/>)}</div> : <EmptyPanel title="No books found just yet." text="Try changing your search or browse another branch."/>}{selectedBook && <BookDetails book={selectedBook} onClose={() => setSelectedBook(null)}/>}</>;
}

function BookDetails({ book, onClose }) {
  return <div className="modal-backdrop" onClick={onClose}><div className="details-modal" onClick={(event) => event.stopPropagation()}><button className="icon-button detail-close" onClick={onClose}><Icon name="close"/></button><div className="detail-cover">{book.cover_url ? <img src={book.cover_url} alt={`Cover of ${book.title}`}/> : <div className="cover-fallback"><span>{initials(book.title)}</span></div>}</div><div className="detail-content"><span className="eyebrow">{book.subject}</span><h2>{book.title}</h2><p className="detail-author">{book.author || 'Author not listed'}</p><div className="detail-divider"/><dl><div><dt>Engineering branch</dt><dd>{book.branch}</dd></div><div><dt>Added to collection</dt><dd>{prettyDate(book.created_at)}</dd></div></dl><span className={book.availability ? 'availability-pill available' : 'availability-pill unavailable'}><i/>{book.availability ? 'Available now' : 'Currently unavailable'}</span><p className="detail-note">Availability is maintained by your campus resource administrator.</p></div></div></div>;
}

export default App;
