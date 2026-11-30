const data = JSON.parse(document.querySelector('#payload').textContent);
const byId = new Map(data.articles.map(a => [a.id, a]));
const el = id => document.getElementById(id);
const storageKey = 'ai-news-archive.visitor.issue.' + data.date;
const edition = new Date(data.date + 'T12:00:00Z');
const dateFormat = new Intl.DateTimeFormat('en-GB', {day:'numeric', month:'long', year:'numeric', timeZone:'UTC'});
let selected = [];
let canSave = true;
let filter = location.hash === '#research' ? 'research' : 'all';

try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(saved)) selected = saved;
} catch { canSave = false; }
selected = [...new Set(selected)].filter(id => byId.has(id));
function node(tag, text, cls) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    if (cls) n.className = cls;
    return n;
}
function action(label, handler, cls) {
    const button = node('button',label,cls);
    button.addEventListener('click',handler);
    return button;
}
// Keep only positive editorial choices, grouped by edition so edits replace a draft.
const historyPrefix = 'ai-news-archive.visitor.picks.';
const commonWords = new Set(('about after again also amid among another before being could first from ' +
    'have into made make more most news only other over says should some than that their them then ' +
    'there these they this those through under using very what when where which while with would your ' +
    'model models artificial intelligence').split(' '));

function recordPicks() {
    const picks = selected.map(id => {
        const {id: storyId, title, topics, research} = byId.get(id);
        return {id: storyId, title, topics, research};
    });
    const editions = [];
    try {
        localStorage.setItem(historyPrefix + data.date, JSON.stringify(picks));
        for (let i = 0; i < localStorage.length; i++) {
            const key = localStorage.key(i);
            if (key.startsWith(historyPrefix) && key < historyPrefix + data.date) editions.push(key);
        }
    } catch { return picks; }
    const unique = new Map(picks.map(p => [p.id, p]));
    for (const key of editions.sort().reverse().slice(0, 7)) {
        try {
            for (const p of JSON.parse(localStorage.getItem(key))) {
                if (typeof p.title === 'string' && Array.isArray(p.topics) && !unique.has(p.id)) unique.set(p.id, p);
            }
        } catch { continue; }
    }
    return [...unique.values()];
}

function storyFeatures(article) {
    const terms = new Set(article.topics.map(t => 'topic:' + t));
    for (const word of article.title.toLowerCase().match(/[a-z0-9]+/g) || []) {
        if (word.length >= 4 && !commonWords.has(word)) terms.add(word);
    }
    return terms;
}

function suggestArticles(articles, picks) {
    const picked = new Map(picks.map(p => [p.id, storyFeatures(p)]));
    const pool = articles.filter(a => !picked.has(a.id));
    if (!picks.length || !pool.length) return [];
    const features = new Map(articles.map(a => [a.id, storyFeatures(a)]));
    const frequency = new Map();
    for (const terms of features.values()) {
        for (const term of terms) frequency.set(term, (frequency.get(term) || 0) + 1);
    }
    const matches = pool.map(article => {
        let best = {article, score: 0, terms: []};
        for (const pick of picks) {
            const terms = [...features.get(article.id)].filter(t => picked.get(pick.id).has(t));
            const score = terms.reduce((sum,t) => sum + Math.log1p(articles.length / frequency.get(t)), 0);
            if (score > best.score) best = {article, score, terms, pick};
        }
        return best;
    });
    matches.sort((a,b) => b.score - a.score || b.article.date.localeCompare(a.article.date));
    const suggestions = [];
    if (matches[0].score > 0) {
        const {article, pick, terms} = matches[0];
        const shared = terms.map(t => t.replace(/^topic:/,'').replaceAll('_',' ')).slice(0,3).join(', ');
        suggestions.push({article, label:'Related to a pick', why:'Shares '+shared+' with “'+pick.title+'”.'});
    }
    const used = new Set(suggestions.map(s=>s.article.id));
    const researchCount = picks.filter(p=>p.research).length;
    const preferResearch = researchCount < picks.length / 2;
    const other = matches.filter(m=>!used.has(m.article.id)).sort((a,b) =>
        a.score - b.score || Number(b.article.research === preferResearch) - Number(a.article.research === preferResearch)
        || b.article.date.localeCompare(a.article.date) || a.article.title.localeCompare(b.article.title))[0];
    if (other) suggestions.push({article:other.article, label:'A different direction',
        why:other.score ? 'Among the stories with the least overlap with your picks.' : 'Explores a different subject from your picks, based on its headline and topic tags.'});
    return suggestions;
}

function renderSuggestions() {
    const suggestions = suggestArticles(data.articles, recordPicks());
    const panel = el('suggestions');
    panel.replaceChildren();
    if (!suggestions.length) panel.append(node('p',selected.length ? 'No further suggestions in this edition.' : 'Pick a story to start exploring related and unfamiliar coverage.','empty'));
    for (const {article, label, why} of suggestions) {
        const row = node('article');
        const heading = node('h3');
        const link = node(article.url ? 'a' : 'span',article.title);
        if (article.url) {link.href=article.url;link.target='_blank';link.rel='noopener noreferrer';}
        heading.append(link);
        const add = action('Add to issue',()=>{selected.push(article.id);updateDraft();},'textbtn');
        row.append(node('span',label,'meta'),heading,node('p',why),add);
        panel.append(row);
    }
}
function updateDraft() {
    try {localStorage.setItem(storageKey,JSON.stringify(selected)); canSave = true;} catch {canSave = false;}
    renderQueue();
    renderFeed();
    renderSuggestions();
}
function visibleArticles() {
    const query = el('search').value.toLowerCase().trim();
    const source = el('source').value;
    return data.articles.filter(a =>
        (filter === 'all' || a.research === (filter === 'research')) &&
        (!source || source === a.source) &&
        (!query || [a.title,a.summary,a.source,...a.topics].join(' ').toLowerCase().includes(query))
    ).sort((a,b) => (el('sort').value === 'title' ? a.title.localeCompare(b.title) : 0) ||
        b.date.localeCompare(a.date) || a.title.localeCompare(b.title));
}
function groupBySource(articles) {
    const groups = new Map();
    for (const article of articles) {
        if (!groups.has(article.source)) groups.set(article.source, []);
        groups.get(article.source).push(article);
    }
    const names = [...new Set([...data.sourceOrder, ...groups.keys()])];
    return names.filter(name => groups.has(name)).map(name => [name, groups.get(name)]);
}

function renderFeed() {
    const articles = visibleArticles();
    const feed = el('feed');
    feed.replaceChildren();
    el('results').textContent = articles.length + (articles.length === 1 ? ' result' : ' results');
    el('bulk').disabled = articles.every(a => selected.includes(a.id));
    document.querySelectorAll('[data-type]').forEach(b => b.setAttribute('aria-pressed',b.dataset.type === filter));
    if (!articles.length) feed.append(node('p','No stories match these filters.','empty'));
    for (const [name, stories] of groupBySource(articles)) {
        const group = node('section', undefined, 'publisher');
        const heading = node('div', undefined, 'publisher-head');
        const title = node('h3', name);
        title.id = 'source-' + encodeURIComponent(name);
        group.setAttribute('aria-labelledby', title.id);
        const count = node('span', stories.length + (stories.length === 1 ? ' story' : ' stories'));
        const add = action('Add all', () => {
            selected = [...new Set([...selected, ...stories.map(a => a.id)])];
            updateDraft();
        });
        add.disabled = stories.every(a => selected.includes(a.id));
        add.setAttribute('aria-label', 'Add all visible stories from ' + name);
        heading.append(title, count, add);
        group.append(heading, ...stories.map(storyRow));
        feed.append(group);
    }
}

function storyRow(a) {
    const row = node('article',undefined,'story');
    row.id = a.id;
    if (a.art) {
        const plate = node('img', undefined, 'story-art');
        plate.src = a.art.src;
        plate.alt = a.art.alt;
        plate.loading = 'lazy';
        row.append(plate);
    }
    const copy = node('div');
    const meta = [a.source,a.date,...a.topics.slice(0,2).map(t=>t.replaceAll('_',' '))];
    copy.append(node('div',meta.filter(Boolean).join('  ·  '),'meta'));
    const title = node('h4');
    const link = node(a.url ? 'a' : 'span',a.title);
    if (a.url) {link.href=a.url; link.target='_blank'; link.rel='noopener noreferrer';}
    title.append(link); copy.append(title,node('p',a.summary));
    const included = selected.includes(a.id);
    const pick = action(included ? '✓' : '+',() => {
        selected = included ? selected.filter(id=>id!==a.id) : [...selected,a.id];
        updateDraft();
        document.getElementById('pick-'+a.id)?.focus({preventScroll:true});
    },'pick');
    pick.id='pick-'+a.id; pick.setAttribute('aria-pressed',included);
    pick.setAttribute('aria-label',(included?'Remove from issue: ':'Add to issue: ')+a.title);
    row.append(copy,pick);
    return row;
}
function renderQueue() {
    const queue = el('queue');
    queue.replaceChildren();
    el('count').textContent = selected.length + (selected.length === 1 ? ' story' : ' stories') + ' in this issue';
    if (!selected.length) queue.append(node('p','Add a story from the reading list to start your issue.','empty'));
    selected.forEach((id,i) => {
        const item = node('div',undefined,'queueitem');
        const copy = node('div');
        copy.append(node('span',i===0?'Lead story':String(i+1).padStart(2,'0'),'queue-label'),node('p',byId.get(id).title));
        const controls = node('div',undefined,'queue-actions');
        for(const [symbol,label,offset] of [['↑','Move up',-1],['↓','Move down',1],['×','Remove',0]]) {
            const button = action(symbol,() => {
                if (offset) [selected[i],selected[i+offset]] = [selected[i+offset],selected[i]];
                else selected.splice(i,1);
                const next = offset ? id : selected[Math.min(i,selected.length-1)];
                updateDraft();
                (document.getElementById('order-'+next+'-0') || el('search')).focus({preventScroll:true});
            });
            button.id='order-'+id+'-'+offset;
            button.disabled = i+offset < 0 || i+offset >= selected.length;
            button.title=label; button.setAttribute('aria-label',label+': '+byId.get(id).title); controls.append(button);
        }
        item.append(copy,controls);queue.append(item);
    });
    el('preview').disabled = !selected.length;
    el('saveState').textContent = canSave ? 'Draft saved in this browser' : 'Browser storage unavailable. Download a copy.';
}
function issueHtml() {
    const stories = selected.map((id,i)=>i===0 ? byId.get(id).lead : byId.get(id).story).join('');
    return data.issue.replace('{{count}}',selected.length+(selected.length===1?' story':' stories')).replace('{{stories}}',()=>stories);
}
function openPreview() {
    el('paper').srcdoc = issueHtml();
    el('reader').showModal();

}
el('preview').onclick=openPreview;
el('close').onclick=()=>el('reader').close();
function downloadIssue() {
    const url = URL.createObjectURL(new Blob([issueHtml()], {type:'text/html;charset=utf-8'}));
    const link = node('a');
    link.href = url;
    link.download = 'ai-newsletter-' + data.date + '.html';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function folderPreference(handle) {
    return new Promise((resolve, reject) => {
        const open = indexedDB.open('ai-ai-corner-newsletter-exports', 1);
        open.onupgradeneeded = () => open.result.createObjectStore('settings');
        open.onerror = () => reject(open.error);
        open.onsuccess = () => {
            const db = open.result;
            const tx = db.transaction('settings', handle ? 'readwrite' : 'readonly');
            const store = tx.objectStore('settings');
            const request = handle ? store.put(handle, 'folder') : store.get('folder');
            tx.oncomplete = () => { db.close(); resolve(request.result); };
            tx.onabort = () => { db.close(); reject(tx.error); };
        };
    });
}

async function saveDatedIssue(root, day, content) {
    const [year, month] = day.split('-');
    const yearDir = await root.getDirectoryHandle(year, {create:true});
    const monthDir = await yearDir.getDirectoryHandle(month, {create:true});
    for (let version = 1; ; version++) {
        const suffix = version === 1 ? '' : '-v' + version;
        const filename = 'ai-newsletter-' + day + suffix + '.html';
        const path = [root.name, year, month, filename].join('/');
        try {
            const existing = await monthDir.getFileHandle(filename);
            if (await (await existing.getFile()).text() === content) return 'Already saved in ' + path;
        } catch (error) {
            if (error.name === 'TypeMismatchError') continue;
            if (error.name !== 'NotFoundError') throw error;
            const file = await monthDir.getFileHandle(filename, {create:true});
            const stream = await file.createWritable();
            await stream.write(content);
            await stream.close();
            return 'Saved in ' + path;
        }
    }
}

function enableFolderExports() {
    const save = el('export');
    save.onclick = downloadIssue;
    if (typeof window.showDirectoryPicker !== 'function' || !window.isSecureContext) return;

    let folder;
    let busy = true;
    let remembered = true;
    const change = el('change-folder');
    const download = el('plain-download');
    download.hidden = false;
    download.onclick = downloadIssue;
    function updateControls() {
        save.textContent = folder ? 'Save to ' + folder.name : 'Choose folder & save';
        save.disabled = change.disabled = busy;
        change.hidden = !folder;
    }
    async function chooseFolder() {
        const options = {id:'ai-newsletters', mode:'readwrite', startIn:folder || 'downloads'};
        folder = await window.showDirectoryPicker(options);
        try {
            await folderPreference(folder);
            remembered = true;
        } catch {
            remembered = false;
        }
    }
    async function handleFolderAction(changeOnly) {
        if (busy) return;
        busy = true;
        updateControls();
        const status = el('export-status');
        status.textContent = '';
        const content = issueHtml();
        try {
            if (changeOnly || !folder) await chooseFolder();
            else if (await folder.requestPermission({mode:'readwrite'}) !== 'granted') {
                status.textContent = 'Folder access was declined. Choose another folder or download the HTML.';
                return;
            }
            if (changeOnly) status.textContent = 'Future issues will save in ' + folder.name + '.';
            else {
                const write = () => saveDatedIssue(folder, data.date, content);
                status.textContent = navigator.locks
                    ? await navigator.locks.request('ai-ai-corner-export-' + data.date, write)
                    : await write();
            }
            if (!remembered) status.textContent += ' This browser can remember the folder only for this visit.';
        } catch (error) {
            if (error.name !== 'AbortError') status.textContent = 'Could not save to this folder. Choose a writable folder or use Download HTML.';
        } finally {
            busy = false;
            updateControls();
        }
    }
    save.onclick = () => handleFolderAction(false);
    change.onclick = () => handleFolderAction(true);
    updateControls();
    folderPreference().then(saved => { if (saved?.kind === 'directory') folder = saved; })
        .catch(() => {}).finally(() => { busy = false; updateControls(); });
}

enableFolderExports();
el('bulk').onclick=()=>{selected=[...new Set([...selected,...visibleArticles().map(a=>a.id)])];updateDraft();};
document.querySelectorAll('[data-type]').forEach(b=>b.onclick=()=>{filter=b.dataset.type;renderFeed();});
window.addEventListener('hashchange',()=>{filter=location.hash==='#research'?'research':'all';renderFeed();});
el('search').oninput=renderFeed;el('sort').onchange=renderFeed;el('source').onchange=renderFeed;
for(const s of [...new Set(data.articles.map(a=>a.source))].sort()) el('source').add(new Option(s,s));
el('dateline').textContent=dateFormat.format(edition);
const thursday=new Date(edition);thursday.setUTCDate(edition.getUTCDate()+4-(edition.getUTCDay()||7));
const week=Math.ceil(((thursday-Date.UTC(thursday.getUTCFullYear(),0,1))/86400000)/7);
el('week').textContent='WEEK '+String(week).padStart(2,'0');
el('deck').textContent=data.articles.length+' stories from '+(el('source').options.length-1)+' sources';
updateDraft();
