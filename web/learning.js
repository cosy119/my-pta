/* Learning tools: browser-owned state, additive to existing grades and drafts. */
const Learning = (() => {
 const KEY='pta.learning.v1', read=()=>{try{return JSON.parse(localStorage.getItem(KEY))||{}}catch{return {}}};
 let state=read(), busy=false;
 const clone=x=>JSON.parse(JSON.stringify(x));let baseline=clone(state);
 const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 function merge(base,ours,theirs){
  if(equal(base,ours))return theirs;
  if(Array.isArray(ours)&&Array.isArray(theirs)&&ours.every(x=>x&&x.id)&&theirs.every(x=>x&&x.id)){const all=new Map(theirs.map(x=>[x.id,x]));for(const x of ours)all.set(x.id,merge(base?.find(b=>b.id===x.id),x,all.get(x.id)));return [...all.values()].sort((a,b)=>(b.started||0)-(a.started||0)).slice(0,50);}
  if(ours&&theirs&&typeof ours==='object'&&typeof theirs==='object'&&!Array.isArray(ours)&&!Array.isArray(theirs)){
   const out={};for(const k of new Set([...Object.keys(base||{}),...Object.keys(ours),...Object.keys(theirs)])){const value=merge(base?.[k],ours[k],theirs[k]);if(value!==undefined)out[k]=value;}return out;
  }
  return ours;
 }
 const tabId=sessionStorage.getItem('pta.tabId')||crypto.randomUUID();sessionStorage.setItem('pta.tabId',tabId);
 function pull(){state=merge(baseline,state,read());baseline=clone(read());}
 /* 日期键：一律 YYYY-MM-DD（本地自然日）。
    ★ 排期原先是毫秒时间戳，比较的是「精确到分」的时刻 —— 晚上 23:50 做完一题，
      第二天 00:10 打开就判到期，可实际上才过了 20 分钟；换时区还会整体错位。
      改成自然日后 `due <= 今天` 直接用字符串比大小就对了。 */
 const dkey=t=>new Date(t).toLocaleDateString('sv-SE');
 const todayKey=()=>dkey(Date.now());
 const plusDays=n=>dkey(Date.now()+n*86400000);
 /* 老数据一次性迁移：due 还是毫秒（数字或 13 位数字串）→ 转成日期键 */
 function migrateReview(){
  let changed=false;
  for(const r of Object.values(state.review||{})){
   if(!r)continue;
   const d=r.due;
   if(typeof d==='number'||(typeof d==='string'&&/^\d{11,}$/.test(d))){
    const t=Number(d);if(t>0){r.due=dkey(t);changed=true;}
   }else if(typeof d==='string'&&/^\d{4}-\d{2}-\d{2}[T ]/.test(d)){r.due=d.slice(0,10);changed=true;}
  }
  if(changed)save();
 }
 /* 错因迁到 mastery.reason：老版本只把错因存在 state.tags 里，服务端不知道。
    这里把本地标签搬到 mastery 缓存（仍是本地动作），随后首屏同步会把它们补推给后端。
    state.tags 继续保留 —— 题面那排复选框读的就是它。 */
 function migrateTagsToMastery(){
  if(typeof applyMasteryLocal!=='function'||typeof masteryOf!=='function')return;
  for(const [pid,arr] of Object.entries(state.tags||{})){
   if(!Array.isArray(arr)||!arr.length)continue;
   const m=masteryOf(Number(pid))||{};
   if(Array.isArray(m.reason)&&m.reason.length)continue;
   applyMasteryLocal(Number(pid),{reason:arr.slice()});
  }
 }
 function subjectName(key){return {python:'Python',ds:'数据结构',cpp:'C++',linux:'Linux'}[key]||key;}
 function subjects(){return [...new Set(PROBLEMS.map(subj))];}
 function subjectOptions(){return '<option value="all">全部科目</option>'+subjects().map(k=>'<option value="'+E(k)+'">'+E(subjectName(k))+'</option>').join('');}
 const save=()=>{pull();state.changed=Date.now();try{localStorage.setItem(KEY,JSON.stringify(state));baseline=clone(state);return true}catch{toast('学习记录保存失败，请先导出备份并检查存储空间','err');return false}};
 const E=esc, name=p=>p? p.title:'题目', subj=p=>p.subject||'python';
 const latest=id=>localSubmissions().find(x=>x.problem_id===id);
 // 一次筛选或渲染共享同一份快照。仅在相应条件实际用到时读存储，
 // 不能跨操作缓存，否则刚提交的答案或另一标签页的更新会被忽略。
 function studyIndex(){
  let history,progress,marks,today;
  function latestFor(pid){
   if(!history){
    history=new Map();
    for(const x of localSubmissions())if(!history.has(x.problem_id))history.set(x.problem_id,x);
   }
   return history.get(pid);
  }
  const local=p=>(progress??=localProgress())[p.id]||{};
  const mark=p=>(marks??=masteryAll())[p.id]||{};
  const attempts=p=>parseInt((p.attempts??local(p).attempts)||0,10);
  const solved=p=>Number(p.total_score)>0&&parseInt((p.best_score??local(p).best_score)||0,10)>=Number(p.total_score);
  const marked=p=>parseInt(mark(p).level,10)===1;
  const star=p=>Object.hasOwn(mark(p),'is_starred')?!!mark(p).is_starred:!!p.is_starred;
  function wrong(p){
   const review=state.review?.[p.id];
   if(review)return review.wrong;
   const last=latestFor(p.id);
   return last?last.verdict!=='AC':attempts(p)>0&&!solved(p);
  }
  function due(p){
   const review=state.review?.[p.id];
   if(!review)return wrong(p)||marked(p);
   const date=String(review.due||'').slice(0,10);
   return !date||date<=(today??=todayKey());
  }
  return {attempts,solved,marked,star,wrong,due,latest:latestFor,mark};
 }
 const wrong=p=>studyIndex().wrong(p),due=p=>studyIndex().due(p);
 const session=()=>state.session&&!state.session.done?state.session:null;
 function roundFor(pid){
  const s=session();
  if(!s?.ids.includes(pid)||window.examRunForProblem?.(pid))return null;
  return s;
 }
 function examAnswer(pid){
  const s=roundFor(pid);
  return s?.exam?(s.answers?.[pid]||{}):null;
 }
 const btn=(t,js)=>'<button class="btn ghost" onclick="'+js+'">'+t+'</button>';
 // 工作台和学习中心共用出题时的到期规则。这里只读，不改变排期或已有练习。
 function reviewOverview(index=studyIndex()){
  const today=todayKey(), active=session();
  let due=0, overdue=0, reviewed=0, next='', hasRecord=!!state.history?.length;
  for(const p of PROBLEMS){
   const r=state.review?.[p.id];
   const day=String(r?.due||'').slice(0,10);
   if(index.due(p)){
    due++;
    if(day && day<today) overdue++;
   }else if(day && (!next || day<next)){
    next=day;
   }
   if(r || index.attempts(p)>0 || index.solved(p)) hasRecord=true;
   // 延后、标记掌握也会更新 at。只有当天确实再次提交，才提示已完成复习。
   if(r?.res && r.at && dkey(r.at)===today && index.attempts(p)>1){
    const last=index.latest(p.id);
    if(last && dkey(last.created_at)===today && last.verdict===r.res) reviewed++;
   }
  }
  const current=active && PROBLEMS.find(p=>p.id===active.ids?.[active.index]);
  return {due,overdue,reviewed,next,hasRecord,active,current};
 }

 function reviewPanel(info, dashboard=false, recent=null){
  const {due,overdue,reviewed,next,hasRecord,active,current}=info;
  const limit=Math.min(100,Math.max(1,Number(state.plan?.dailyLimit)||20));
  const actions=[];
  let heading, hint;
  if(current){
   heading=(active.exam?'模拟考试':'连续练习')+' · 第 '+(Number(active.index)+1)+' / '+active.ids.length+' 题';
   hint=subjectName(subj(current))+' · '+current.title;
   actions.push('<button class="btn" onclick="Learning.resume()">'+(active.exam?'继续考试':'继续上次练习')+'</button>');
  }else if(due){
   heading='今日待复习 '+due+' 题';
   hint=(overdue?'其中 '+overdue+' 题已逾期。':'')+'每轮最多 '+limit+' 题，答对后按下次日期安排回顾。';
  }else if(hasRecord || recent){
   heading=reviewed?'今日复习已完成':'今天没有到期题';
   hint=recent?'上次提交 · '+subjectName(subj(recent))+' · '+recent.title:
     (next?'下次复习安排在 '+next+'。':'可以开始一组新题，或回顾之前的练习。');
  }else{
   heading=dashboard?'从第一道题开始':'开始第一次练习';
   hint=dashboard?'按科目和章节选题，提交后在这里查看学习进度。':'选好科目和题量，就可以开始答题。';
  }
  if(due){
   if(current) hint+=' · 今日待复习 '+due+' 题';
   actions.push(dashboard
    ? '<a class="btn'+(current?' ghost':'')+'" href="#/learn">'+(current?'查看待复习题':'去复习')+'</a>'
    : '<button class="btn'+(current?' ghost':'')+'" onclick="Learning.start(true)">开始今日复习</button>');
  }else if(dashboard && !current){
   actions.push(recent?'<a class="btn" href="#/p/'+encodeURIComponent(recent.id)+'">回看上次题目</a>':
    (hasRecord?'<a class="btn" href="#/learn">再练一组</a>':'<a class="btn" href="#/">去题集选题</a>'));
  }else if(!dashboard){
   actions.push(btn('选择练习条件',"const setup=document.getElementById('learnSetup');setup.focus();setup.scrollIntoView({block:'start'})"));
  }
  if(!dashboard && active) actions.push(btn('结束本轮并查看总结','Learning.finish()'));
  return '<div class="learnToday"><div><h2>'+E(heading)+'</h2><p class="hintline">'+E(hint)+'</p></div>'
   +'<div class="btnrow">'+actions.join('')+'</div></div>';
 }

 function home(){
  if(window.CodeLab?.route())return;
  if(window.Snippets?.route())return;
  if(window.LearnTools?.route())return;
  const resultId=location.hash.split('/results/')[1];
  if(resultId){resultPage(resultId);return;}
  const index=studyIndex();
  const forms=state.forms||{}, groups={};
  PROBLEMS.forEach(p=>{const subject=subj(p);(groups[subject]??={});(groups[subject][p.source_section||'未分章']??=[]).push(p);});
  let bytes=0;for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k.startsWith('pta.'))bytes+=(k.length+localStorage.getItem(k).length)*2;}
  const bookmarks=Object.entries(state.notes||{}).flatMap(([slug,n])=>{
   const saved=n.bookmarks|| (n.bookmark?[{anchor:n.anchor||'',title:n.title||slug}]:[]);
   return saved.map(m=>'<li><a href="#/notes/'+encodeURIComponent(slug)+(m.anchor?'#'+encodeURIComponent(m.anchor):'')+'">'+E(n.title||slug)+(m.anchor?' · '+E(m.title):'')+'</a></li>');
  }).join('');
  document.getElementById('app').innerHTML=`<div class="learn reviewPage studyHome">
   <h1 class="reviewTitle">学习中心</h1>
   ${reviewPanel(reviewOverview(index))}
   <section id="learnSetup" tabindex="-1"><h2>组一份练习</h2><div class="learnFields">
   <label>科目<select id="lSubject">${subjectOptions()}</select></label>
   <label>章节<select id="lChapter"></select></label><label>题数<input id="lCount" type="number" min="1" max="100" value="10"></label>
   <label>模式<select id="lMode"><option value="practice">连续练习</option><option value="exam">模拟考试（逐题提交）</option><option value="batch">考试（统一交卷评测）</option></select></label>
   <label id="lTimeField" hidden>考试分钟<input id="lMinutes" type="number" min="1" max="180" value="30"></label></div>
   <details class="learnAdvanced"><summary>高级选项：题型、范围、错因与顺序</summary><div class="learnFields">
   <label>题型<select id="lType"><option value="all">全部</option><option value="theory">理论题</option><option value="code">编程题</option></select></label>
   <label>范围<select id="lScope"><option value="all">全部</option><option value="new">未做</option><option value="wrong">最近答错</option><option value="star">收藏</option><option value="review">今日到期</option><option value="marked">自评需复习</option></select></label>
   <label>错因<select id="lTag"><option value="">全部错因</option><option>概念不清</option><option>边界遗漏</option><option>审题错误</option><option>语法错误</option></select></label><label class="learnCheck"><input id="lShuffle" type="checkbox" checked>随机顺序</label></div></details>
   <div class="practiceLaunch"><div><p id="lMatch" role="status" aria-live="polite"></p><p class="hintline" id="lModeHint"></p></div><div class="btnrow"><button class="btn" id="lStart" onclick="Learning.start(false)">开始练习</button>${btn('恢复默认','Learning.resetForms()')}</div></div></section>
   <nav class="learnLinks" aria-label="学习工具"><a href="#/learn/stats">学习周报</a><a href="#/learn/calendar">复习日历</a><a href="#/learn/print">打印复习单</a><a href="#/learn/tasks">评测任务</a><a href="#/learn/snippets">代码片段库</a><a href="#/learn/lab">代码实验室</a></nav>
   <section><h2>最近练习</h2>${(state.history||[]).length?(state.history||[]).map(x=>'<p><a href="#/learn/results/'+x.id+'">'+E(new Date(x.started).toLocaleString())+' · '+(x.exam?'模拟考试':'连续练习')+' · '+Object.keys(x.results||{}).length+'/'+x.ids.length+'题</a></p>').join(''):'<p class="hintline">完成一轮练习后，可以在这里查看成绩和重练错题。</p>'}</section>
   <section><h2>章节学习概览</h2>${Object.entries(groups).map(([subject,chapters])=>'<details class="learnChapter" '+(forms.lSubject===subject?'open':'')+'><summary>'+E(subjectName(subject))+' · '+Object.values(chapters).flat().filter(index.solved).length+'/'+Object.values(chapters).flat().length+'题已满分</summary><div class="learnTable"><table class="ptable"><thead><tr><th>章节</th><th>未做</th><th>已尝试</th><th>已满分</th><th>今日到期</th></tr></thead><tbody>'+Object.entries(chapters).map(([title,ps])=>'<tr><td><a href="#/set/'+subject+(lecOf(title)?'/lecture/'+lecOf(title):'')+'">'+E(title)+'</a></td><td>'+ps.filter(p=>!index.attempts(p)).length+'</td><td>'+ps.filter(p=>index.attempts(p)>0).length+'</td><td>'+ps.filter(index.solved).length+'</td><td>'+ps.filter(index.due).length+'</td></tr>').join('')+'</tbody></table></div></details>').join('')}</section>
   <section><h2>笔记书签</h2>${bookmarks?'<ul>'+bookmarks+'</ul>':'<p class="hintline">还没有书签。阅读时可收藏当前小节，稍后从这里继续。</p><a href="#/notes">去读笔记 →</a>'}${Object.entries(state.notes||{}).filter(([,n])=>n.status).map(([slug,n])=>'<p><a href="#/notes/'+encodeURIComponent(slug)+'">'+E(n.title||slug)+'</a> · '+E(n.status)+'</p>').join('')}</section>
   <section><h2>备份与存储</h2><p>提交记录 ${localSubmissions().length} 条 · 约 ${(bytes/1024/1024).toFixed(2)} MB（估算）</p><p id="lBackupStatus">${backupText()}</p>${btn('导出完整备份','exportProgress()')}</section></div>`;
  for(const id of ['lSubject','lCount','lMode','lMinutes','lType','lScope','lTag'])if(forms[id]!=null)document.getElementById(id).value=forms[id];
  if(forms.lShuffle!=null)document.getElementById('lShuffle').checked=forms.lShuffle;
  chapters();if(forms.lChapter&&[...document.getElementById('lChapter').options].some(x=>x.value===forms.lChapter))document.getElementById('lChapter').value=forms.lChapter;
  document.querySelectorAll('.learnFields input,.learnFields select').forEach(el=>{el.addEventListener('change',()=>{if(el.id==='lSubject')chapters();storeForms();updateSetup();});if(el.type==='number')el.addEventListener('input',()=>{storeForms();updateSetup()});});
  updateSetup();
 }
 function selectedProblems(){
  const val=id=>document.getElementById(id).value;
  const tag=val('lTag'),subject=val('lSubject'),chapter=val('lChapter'),type=val('lType');
  const index=studyIndex();
  const matches={new:p=>!index.attempts(p),wrong:index.wrong,star:index.star,
                 review:index.due,marked:index.marked}[val('lScope')];
  return PROBLEMS.filter(p=>(!tag||state.tags?.[p.id]?.includes(tag))
   &&(subject==='all'||subj(p)===subject)
   &&(chapter==='all'||p.source_section===chapter)
   &&(type==='all'||(p.line==='text')===(type==='theory'))
   &&(!matches||matches(p)));
 }
 function storeForms(){state.forms={};document.querySelectorAll('.learnFields input,.learnFields select').forEach(el=>state.forms[el.id]=el.type==='checkbox'?el.checked:el.value);save();}
 function resetForms(){state.forms={};save();home();}
 function updateSetup(){
  const exam=document.getElementById('lMode').value!=='practice';document.getElementById('lTimeField').hidden=!exam;
  const n=Math.min(100,Math.max(1,Number(document.getElementById('lCount').value)||10)),matches=selectedProblems().length,take=Math.min(n,matches);
  document.getElementById('lMatch').textContent='匹配 '+matches+' 题 · 本轮抽取 '+take+' 题';const start=document.getElementById('lStart');start.textContent='开始'+take+'题'+(exam?'考试':'练习');start.disabled=!take;
  document.getElementById('lModeHint').textContent=document.getElementById('lMode').value==='batch'?'本场考试自动保存答案，交卷时统一评测。离开仍继续计时。':exam?'本场考试内自动保留已填写答案；每题提交后计分，交卷统一展示。离开仍继续计时。':'练习可随时继续；重新进入选择题保持未作答，历史答案可主动查看。';
 }
 function fingerprint(){
  const b=oldBundle(),notes=Object.fromEntries(Object.entries(state.notes||{}).map(([k,n])=>[k,n]));
  const text=JSON.stringify({local:b.local,drafts:b.drafts,mastery:b.mastery,submissions:b.submissions,review:state.review,tags:state.tags,notes,session:state.session,history:state.history,plan:state.plan,cases:state.testCases,jobs:state.jobs,snippets:state.snippets,labDraft:state.labDraft,labExperiments:state.labExperiments});
  let hash=2166136261;for(let i=0;i<text.length;i++){hash^=text.charCodeAt(i);hash=Math.imul(hash,16777619);}return (hash>>>0).toString(16);
 }
 function backupText(){return '最近导出：'+(state.backup?new Date(state.backup).toLocaleString():'尚未导出')+' · '+(state.backupHash===fingerprint()?'当前学习数据已备份':'有新学习数据待备份（含成绩、草稿和标注）');}
 function archive(s){state.history??=[];const id=String(s.started);const item=JSON.parse(JSON.stringify({...s,id}));state.history=[item,...state.history.filter(x=>x.id!==id)].slice(0,50);return item;}
 // 超长的不同输出无法从静态题库推导。缓存只供复盘，写失败时仍能交卷并查看预览。
 async function outputCache(key,text){
  try{
   const cache=await caches.open('pta.caseOutput.v1');
   const url='__case_output__/'+encodeURIComponent(key);
   if(text!==undefined)return await cache.put(url,new Response(text));
   return await (await cache.match(url))?.text();
  }catch{return undefined;}
 }
 function compactResult(r){
  if(!r?.cases?.length)return r;
  const limit=4096;
  return {...r,cases:r.cases.map(c=>{
   const item={...c};
   if(c.stdin?.length>limit)delete item.stdin;
   if(c.expected?.length>limit){
    item.expectedLength=c.expected.length;
    delete item.expected;
   }
   if(c.stdout?.length>limit){
    if(c.stdout===c.expected){item.sameOutput=true;delete item.stdout;}
    else{
     item.outputKey=crypto.randomUUID();
     outputCache(item.outputKey,c.stdout);
     item.stdout=c.stdout.slice(0,512)+'\n…（实际输出过长，仅保留预览）';
    }
   }
   for(const k of ['detail','stderr'])if(c[k]?.length>limit)item[k]=c[k].slice(0,512)+'…';
   return item;
  })};
 }
 async function caseDiff(pid,result,index){
  const c=result.cases[index];
  let expected=c.expected,stdout=c.stdout;
  if(c.expectedLength){
   const sid=state.jobs?.[result.jobId]?.submissionId||result.submissionId;
   if(sid&&!OFFLINE){
    const receipt=await api('/api/submissions/'+Number(sid)+'?with_cases=1');
    if(Number(receipt.problem_id)===pid)expected=receipt.cases[index]?.expected;
   }else if(OFFLINE){
    const p=localProblem(pid);
    if(BANK_SPLIT)await ensureSubject(p.subject);
    const full=await ensureCases(localProblem(pid));
    const source=full.cases?.[index];
    expected=source?.expected_stdout??source?.expected;
   }
   if(expected?.length!==c.expectedLength)throw Error('测试点不可用');
  }
  if(c.sameOutput)stdout=expected;
  else if(c.outputKey)stdout=await outputCache(c.outputKey)??stdout;
  return diff(expected,stdout);
 }
 function resultPage(id){
  const s=(state.history||[]).find(x=>x.id===id)||(String(state.session?.started)===id?state.session:null);
  if(!s){document.getElementById('app').innerHTML='<div class="learn"><h1>练习记录不存在</h1><a href="#/learn">返回学习中心</a></div>';return;}
  const rs=Object.values(s.results||{}),score=rs.reduce((n,r)=>n+Number(r.score||0),0),max=s.ids.reduce((n,id)=>n+Number(PROBLEMS.find(p=>p.id===id)?.total_score||0),0);
  document.getElementById('app').innerHTML='<div class="learn" id="lSummary"><a href="#/learn">← 学习中心</a><h1 tabindex="-1">本轮总结</h1><p>'+(s.exam?'模拟考试':'连续练习')+' · '+(s.auto?'到时自动交卷 · ':'')+'用时 '+Math.max(1,Math.round(((s.done||Date.now())-s.started)/60000))+' 分钟</p><div class="learnToday"><b>'+score+' / '+max+' 分</b><span>'+rs.length+' / '+s.ids.length+'题已提交 · '+rs.filter(r=>r.verdict==='AC').length+'题答对</span></div><div class="btnrow">'+btn('重练本轮错题',"Learning.retry('"+id+"')")+btn('导出本轮记录',"Learning.exportRound('"+id+"')")+'</div>'+s.ids.map(pid=>{const r=s.results?.[pid],draft=s.answers?.[pid],p=PROBLEMS.find(p=>p.id===pid);return '<details><summary>'+E(name(p))+' · '+E(r?(VERDICT_TXT[r.verdict]||r.verdict):(hasAnswer(draft)?'已填写，未提交':'未作答'))+(s.flags?.[pid]?' · 待检查':'')+'</summary><pre>'+E(r?.answer??draft?.text??'')+'</pre>'+(r?'<p>'+Number(r.score||0)+' / '+Number(r.max_score||0)+' 分</p><p>'+E(r.message||'')+'</p>'+(r.cases||[]).map((c,i)=>'<details data-pid="'+Number(pid)+'" data-case-index="'+i+'"><summary>测试点 · '+E(c.verdict)+'</summary></details>').join(''):'<p>未提交的填写内容仅保留供回顾，不计分。</p>')+'<a href="#/p/'+pid+'">重新练习</a></details>';}).join('')+'<p class="hintline">保留最近50轮练习，完整备份包含这些记录。</p></div>';
  for(const el of document.querySelectorAll('#lSummary [data-case-index]')){
   el.addEventListener('toggle',async()=>{
    if(!el.open||el.dataset.loading||el.querySelector('.learnDiff'))return;
    const pid=Number(el.dataset.pid),index=Number(el.dataset.caseIndex);
    el.dataset.loading='1';
    el.querySelector('p')?.remove();
    try{el.insertAdjacentHTML('beforeend',await caseDiff(pid,s.results[pid],index));}
    catch{el.insertAdjacentHTML('beforeend','<p>暂时无法加载测试点，请重新展开重试。</p>');}
    finally{delete el.dataset.loading;}
   });
  }
  document.querySelector('#lSummary h1').focus({preventScroll:true});
 }
 function exportRound(id){const s=state.history?.find(x=>x.id===id);if(!s)return;const url=URL.createObjectURL(new Blob([JSON.stringify(s,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='practice-'+id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 function retry(id){const s=state.history?.find(x=>x.id===id),ids=s?.ids.filter(pid=>s.results?.[pid]?.verdict!=='AC');if(!ids?.length){toast('本轮没有需要重练的错题');return;}if(session()&&!confirm('开始重练会结束当前练习，继续吗？'))return;if(session())archive({...session(),done:Date.now()});state.session={ids,index:0,results:{},answers:{},flags:{},started:Date.now(),exam:false,deadline:0};save();resume();}

 function chapters(){const v=document.getElementById('lSubject').value;const arr=[...new Set(PROBLEMS.filter(p=>v==='all'||subj(p)===v).map(p=>p.source_section).filter(Boolean))];document.getElementById('lChapter').innerHTML='<option value="all">全部章节</option>'+arr.map(x=>'<option>'+E(x)+'</option>').join('')}
 function start(review){
  let ps=review?PROBLEMS.filter(studyIndex().due):selectedProblems();
  if(!ps.length){toast('当前范围没有题目，请调整条件','err');return;}
  if(session()&&!confirm('结束当前练习并开始新一轮？'))return;
  captureAnswer();if(session())archive({...session(),done:Date.now()});
  const val=id=>document.getElementById(id).value;
  if(!review&&document.getElementById('lShuffle').checked)for(let i=ps.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[ps[i],ps[j]]=[ps[j],ps[i]];}
  const n=review?Math.min(100,Math.max(1,Number(state.plan?.dailyLimit)||20)):Math.min(100,Math.max(1,Number(val('lCount'))||10)),exam=!review&&val('lMode')!=='practice';
  if(!review)storeForms();state.session={ids:ps.slice(0,n).map(p=>p.id),index:0,results:{},answers:{},flags:{},started:Date.now(),owner:tabId,mode:review?'practice':val('lMode'),exam,deadline:exam?Date.now()+Math.min(180,Math.max(1,Number(val('lMinutes'))||30))*60000:0};if(save())resume();
 }

 function resume(){pull();const s=session();if(!s)return;if(s.exam&&!s.owner){s.owner=tabId;save();}if(s.exam&&s.owner&&s.owner!==tabId){if(!confirm('本场考试已在另一个标签页打开。在此页接管？'))return;s.owner=tabId;save();}if(s.exam&&Date.now()>=s.deadline){finish(true);return}location.hash='#/p/'+s.ids[s.index];if(SET.view==='p'&&SET.id===s.ids[s.index])banner()}
 function jump(i){captureAnswer();const s=session();if(!s)return;s.index=Math.max(0,Math.min(i,s.ids.length-1));save();resume();}
 function hasAnswer(a){return !!(a&&(a.choices?.length||a.text?.trim()));}
 function captureAnswer(){
  if(SET.view!=='p'||!CUR||SET.id!==CUR.id)return;
  const s=roundFor(CUR.id),root=document.querySelector('.ptitle');
  if(!s?.exam||(s.owner&&s.owner!==tabId)||root?.dataset.examRestored!==String(s.started))return;
  s.answers??={};const choices=[...document.querySelectorAll('.choice input:checked')].map(x=>Number(x.closest('.choice').dataset.i));
  const text=CUR.is_choice?(questionTypeKey(CUR)==='true_false'?(document.querySelector('.choice input:checked')?.closest('.choice').dataset.v||''):choices.map(i=>String.fromCharCode(65+i)).join('')):codeValue();
  const prev=s.answers[CUR.id];
  const lang=CUR.line==='text'?'text':document.getElementById('langSel')?.value||prev?.lang||CUR.line;
  const interpreter=document.getElementById('interpSel')?.value;
  const next={...prev,choices,text,lang};
  if(interpreter)next.interpreter=interpreter;
  if(!equal(prev,next)){s.answers[CUR.id]=next;save();}
 }
 function restoreAnswer(){
  if(SET.view!=='p'||!CUR||SET.id!==CUR.id)return;
  const s=roundFor(CUR.id),root=document.querySelector('.ptitle');
  if(!s?.exam||!root||root.dataset.examRestored===String(s.started))return;
  root.dataset.examRestored=String(s.started);
  const a=s.answers?.[CUR.id]||{};
  for(const [key,value] of [['langSel',a.lang],['interpSel',a.interpreter]]){
   const sel=document.getElementById(key);
   if(sel&&value&&Array.from(sel.options).some(opt=>opt.value===value)){
    sel.value=value;
    if(key==='langSel')onLangChange();
   }
  }
  if(CUR.is_choice)document.querySelectorAll('.choice').forEach(x=>{const on=a.choices?.includes(Number(x.dataset.i));x.querySelector('input').checked=!!on;x.classList.toggle('on',!!on);});
  else{const input=document.getElementById('codeBox');if(input)input.value=a.text||'';if(smartEditor&&smartEditorProblemId===CUR.id&&codeValue()!==(a.text||''))smartEditor.view.dispatch({changes:{from:0,to:smartEditor.view.state.doc.length,insert:a.text||''}});}
 }
 function finish(force=false){
  captureAnswer();const s=session();if(!s)return;if(s.exam&&s.owner&&s.owner!==tabId){toast('请先在本页接管考试');return;}const missing=s.ids.filter(id=>!s.results?.[id]).length,flagged=s.ids.filter(id=>s.flags?.[id]).length;
  const batch=s.mode==='batch';
  const question=batch?'确认结束本轮？还有 '+s.ids.filter(id=>!hasAnswer(s.answers?.[id])).length+' 题未作答，'+flagged+' 题待检查。已填写的答案将统一评测。':'确认结束本轮？还有 '+missing+' 题未提交，'+flagged+' 题待检查。已填写但未提交的内容会保留，不计分。';
  if(!force&&!confirm(question))return;
  // 刷新后计时器可能先于题库就绪，提交计划必须能找到本场所有已填写的题目。
  const jobs=batch?window.LearnTools?.planExam(s):[];
  if(!jobs)return;
  const prior=state;
  const completed={...s,done:Date.now(),auto:!!force,results:{...s.results}};
  // 允许仍然打开的老轮次归档，不批量改写历史记录。
  for(const [pid,r] of Object.entries(completed.results))completed.results[pid]=compactResult(r);
  state={...state,session:completed};
  const item=archive(completed);
  if(jobs.length)state.jobs={...state.jobs,...Object.fromEntries(jobs.map(j=>[j.id,j]))};
  if(!save()){state=prior;return;}
  if(jobs.length)window.LearnTools.queueExam(jobs);
  document.body.classList.remove('examActive');location.hash='#/learn/results/'+item.id;if(SET.view==='learn')home();
 }

 function flag(){const s=session();if(s){s.flags[CUR.id]=!s.flags[CUR.id];save();banner()}}
 function banner(){
  document.getElementById('learnBanner')?.remove();const s=roundFor(CUR?.id),active=s&&SET.view==='p';document.body.classList.toggle('examActive',!!(active&&s.exam));if(!active)return;
  s.index=s.ids.indexOf(CUR.id);const b=document.createElement('div');b.id='learnBanner';b.className='learnBanner';
  const elsewhere=s.exam&&s.owner&&s.owner!==tabId;
  const remaining=Math.max(0,Math.ceil((s.deadline-Date.now())/1000)),clock=Math.floor(remaining/60)+':'+String(remaining%60).padStart(2,'0');
  b.innerHTML=(elsewhere?'<p role="status">考试正在其他标签页进行。'+btn('在此页接管','Learning.resume()')+'</p>':'')+'<div class="learnBannerMain"><b>'+(s.exam?'模拟考试':'连续练习')+' '+(s.index+1)+' / '+s.ids.length+'</b>'+(s.exam?'<span id="lClock" aria-label="剩余时间">剩余 '+clock+'</span>':'')+'<span>'+Object.keys(s.results).length+'题已提交</span><a href="#/learn">'+(s.exam?'返回（计时继续）':'暂停 / 返回')+'</a>'+btn('结束本轮','Learning.finish()')+'</div><div class="btnrow"><button class="btn ghost" onclick="Learning.jump('+(s.index-1)+')" '+(!s.index?'disabled':'')+'>上一题</button><button class="btn ghost" onclick="Learning.jump('+(s.index+1)+')" '+(s.index===s.ids.length-1?'disabled':'')+'>下一题</button>'+btn(s.flags[CUR.id]?'取消待检查':'标记待检查','Learning.flag()')+'<details class="learnAnswerCard"><summary>答题卡</summary><div>'+s.ids.map((id,i)=>{const status=s.results[id]?'已提交':hasAnswer(s.answers?.[id])?'已填写':'未作答';return '<button class="btn ghost" aria-label="第'+(i+1)+'题 '+status+(s.flags[id]?' 待检查':'')+'" onclick="Learning.jump('+i+')">'+(i+1)+(s.results[id]?' ✓':hasAnswer(s.answers?.[id])?' ·':'')+(s.flags[id]?' ?':'')+'</button>';}).join('')+'</div></details></div>';
  document.getElementById('app').prepend(b);
 }

 /* 复习排期同步（服务端 review_states）。
    ★ 双向：本地更新的（at 更新）推上去；服务端更新的（last 更新）拿回来。
      两边都有就以「谁更晚」为准 —— 不做版本向量，单用户场景用时间戳足够。
    ★ 匿名/离线静默跳过，不 toast：这是后台同步，不该打断做题。 */
 async function pushReviews(ids){
  if(OFFLINE||typeof api!=='function')return;
  const items=(ids||[]).map(id=>{const x=state.review?.[id];if(!x)return null;return {problem_id:Number(id),due:String(x.due||'').slice(0,10),days:Math.max(1,Number(x.days)||1),wrong:x.wrong?1:0,streak:Math.max(0,Number(x.streak)||0),last:String(x.at||0),res:String(x.res||'')};}).filter(Boolean);
  if(!items.length)return;
  try{await api('/api/reviews',{method:'PUT',body:{items}});}catch(e){/* 下次首屏同步会再补一次 */}
 }
 async function syncReviews(){
  if(OFFLINE||typeof api!=='function')return;
  try{
   const r=await api('/api/reviews'),remote=new Map((r.items||[]).map(x=>[Number(x.problem_id),x]));
   state.review??={};const push=[];let changed=false;
   for(const [id,x] of remote){
    const local=state.review[id];
    if(!local){state.review[id]={wrong:!!x.wrong,days:x.days||1,due:String(x.due||'').slice(0,10),at:Number(x.last||0)||0,streak:x.streak||0,res:x.res||''};changed=true;continue;}
    if(Number(x.last||0)>Number(local.at||0)){Object.assign(local,{wrong:!!x.wrong,days:x.days||1,due:String(x.due||'').slice(0,10),at:Number(x.last||0),streak:x.streak||0,res:x.res||''});changed=true;}
    else if(Number(local.at||0)>Number(x.last||0))push.push(id);
   }
   for(const id of Object.keys(state.review))if(!remote.has(Number(id))&&state.review[id])push.push(id);
   if(changed)save();
   if(push.length)await pushReviews(push);
  }catch(e){/* 后端不可用时保留本地排期 */}
 }
 function record(r){if(r._recorded)return;if(!CUR||['pending','judging'].includes(r.verdict))return;captureAnswer();const id=CUR.id;state.review??={};const old=state.review[id]||{},good=r.verdict==='AC',days=good?Math.min(30,(old.days||1)*2):1;state.review[id]={wrong:!good,days,due:plusDays(days),at:Date.now(),streak:good?((old.streak||0)+1):0,res:r.verdict};const s=roundFor(id);if(s){s.results[id]=compactResult({submissionId:r.id,verdict:r.verdict,score:r.score,max_score:r.max_score,cases:r.cases||[],message:r.message||'',answer:typeof r.code==='string'?r.code:(latest(id)?.code ?? (CUR.line==='text'?readTheoryAnswer():codeValue()))});}save();pushReviews([id]);banner()}
 function tags(){if(SET.view!=='p'||!CUR||document.getElementById('lTags'))return;const box=document.querySelector('[data-pnotebox]');if(!box)return;const d=document.createElement('div');d.id='lTags';d.innerHTML='<p>错因分类</p>'+['概念不清','边界遗漏','审题错误','语法错误'].map(t=>'<label style="margin-right:14px"><input type="checkbox" '+(state.tags?.[CUR.id]?.includes(t)?'checked':'')+' onchange="Learning.tag(this)"> '+t+'</label>').join('');box.append(d)}
 function tag(el){state.tags??={};const arr=[...document.querySelectorAll('#lTags input:checked')].map(x=>x.parentElement.textContent.trim());state.tags[CUR.id]=arr;save();if(typeof pushReason==='function')pushReason(CUR.id,arr)}
 /* 服务端拉回的错因回填到界面（复选框）。与本地一致时不写，避免无谓的 save() */
 function applyReason(pid,arr){
  state.tags??={};const next=Array.isArray(arr)?arr.slice():[],cur=state.tags[pid]||[];
  if(JSON.stringify(cur)===JSON.stringify(next))return;
  state.tags[pid]=next;save();
  if(SET.view==='p'&&CUR&&CUR.id===Number(pid))document.querySelectorAll('#lTags input').forEach(el=>{el.checked=next.includes(el.parentElement.textContent.trim());});
 }
 const tagsOf=id=>state.tags?.[id]||[];
 function note(){
  if(SET.view!=='note'||!document.querySelector('.noteTitle')||document.getElementById('lNote'))return;
  const slug=SET.slug,n=state.notes?.[slug]||{},bar=document.createElement('div');bar.id='lNote';bar.className='noteReadTools';
  bar.innerHTML=btn('收藏当前小节','Learning.markNote()')+'<label>阅读状态 <select onchange="Learning.noteStatus(this.value)"><option value="">未标记</option><option>已读</option><option>需要重看</option></select></label><button class="btn ghost" onclick="window.scrollTo({top:0,behavior:\'smooth\'})">回到顶部</button>';
  document.querySelector('.noteTitle').after(bar);bar.querySelector('select').value=n.status||'';
  document.querySelectorAll('#noteBody h1[id],#noteBody h2[id],#noteBody h3[id],#noteBody h4[id]').forEach(h=>{const button=document.createElement('button');button.className='noteSectionBookmark';button.type='button';button.dataset.anchor=h.id;button.dataset.title=h.textContent;button.addEventListener('click',()=>markNote(h.id));h.append(button);});
  updateNoteControls();if(!SET.anchor&&n.y)requestAnimationFrame(()=>{if(SET.view==='note'&&SET.slug===slug)scrollTo(0,n.y);});
 }
 function noteData(){state.notes??={};const n=state.notes[SET.slug]??={title:document.querySelector('.noteTitle')?.textContent||SET.slug};if(!Array.isArray(n.bookmarks))n.bookmarks=n.bookmark?[{anchor:n.anchor||'',title:n.title||SET.slug}]:[];return n;}
 function currentHeading(){return [...document.querySelectorAll('#noteBody h1[id],#noteBody h2[id],#noteBody h3[id],#noteBody h4[id]')].filter(h=>h.getBoundingClientRect().top<=180).at(-1);}
 function updateNoteControls(){
  if(SET.view!=='note'||!document.getElementById('lNote'))return;const n=state.notes?.[SET.slug]||{},marks=n.bookmarks||(n.bookmark?[{anchor:n.anchor||''}]:[]),anchor=currentHeading()?.id||'';
  const top=document.querySelector('#lNote button');const text=marks.some(x=>x.anchor===anchor)?'取消当前小节书签':'收藏当前小节';if(top.textContent!==text)top.textContent=text;
  document.querySelectorAll('.noteSectionBookmark').forEach(b=>{const on=marks.some(x=>x.anchor===b.dataset.anchor),label=(on?'取消书签：':'收藏小节：')+b.dataset.title;b.setAttribute('aria-label',label);b.setAttribute('aria-pressed',String(on));if(b.textContent!==(on?'已收藏':'收藏'))b.textContent=on?'已收藏':'收藏';});
 }
 function markNote(anchor){
  const n=noteData(),h=anchor?document.getElementById(anchor):currentHeading();anchor=anchor??h?.id??'';
  const button=h?.querySelector('.noteSectionBookmark'),title=button?.dataset.title||h?.textContent||n.title;
  const found=n.bookmarks.some(x=>x.anchor===anchor);n.bookmarks=found?n.bookmarks.filter(x=>x.anchor!==anchor):[...n.bookmarks,{anchor,title}];n.bookmark=n.bookmarks.length>0;n.anchor=n.bookmarks[0]?.anchor||'';save();updateNoteControls();
 }
 function noteStatus(v){noteData().status=v;save();}
 function visible(s){return String(s??'').replaceAll(' ','·').replaceAll('\t','→\t').replaceAll('\n','↵\n')}
 function diff(a,b){a=String(a??'');b=String(b??'');let i=0,j=0;while(i<Math.min(a.length,b.length)&&a[i]===b[i])i++;while(j<Math.min(a.length,b.length)-i&&a[a.length-1-j]===b[b.length-1-j])j++;const line=s=>E(visible(s.slice(0,i)))+'<mark>'+E(visible(s.slice(i,s.length-j)))+'</mark>'+E(visible(j?s.slice(-j):''));return '<div class="learnDiff"><div>预期 / 较早版本<pre>'+line(a)+'</pre></div><div>实际 / 较新版本<pre>'+line(b)+'</pre></div></div>'}
 function submissions(){const items=localSubmissions();document.getElementById('app').innerHTML='<div class="learn"><h1>提交记录与对比</h1><p>浏览器历史 '+items.length+' 条。可选择同一道题的两次提交进行对比。</p><div class="learnFields"><label>题目<input id="lsQuery" placeholder="题号或标题" oninput="Learning.filterSubs()"></label><label>结果<select id="lsVerdict" onchange="Learning.filterSubs()"><option value="">全部</option>'+[...new Set(items.map(x=>x.verdict))].map(x=>'<option>'+E(x)+'</option>').join('')+'</select></label><label>日期<input id="lsDate" type="date" onchange="Learning.filterSubs()"></label></div>'+btn('对比选中的两次提交','Learning.compare()')+'<div id="lCompare"></div><div id="lRecords"></div><details><summary>合并查看后端最近记录</summary><div id="lRemote"></div></details></div>';filterSubs();if(!OFFLINE)api('/api/submissions?limit=200').then(r=>{const el=document.getElementById('lRemote');if(el)el.textContent=(r.items||[]).map(x=>name(PROBLEMS.find(p=>p.id===x.problem_id))+' · '+x.verdict+' · '+x.created_at).join('\n')}).catch(()=>{const el=document.getElementById('lRemote');if(el)el.textContent='后端记录加载失败，请稍后重试'})}
 function filterSubs(){const q=document.getElementById('lsQuery').value.toLowerCase(),v=document.getElementById('lsVerdict').value,d=document.getElementById('lsDate').value;document.getElementById('lRecords').innerHTML=localSubmissions().map((x,i)=>({x,i})).filter(({x})=>(!q||(x.problem_id+' '+name(PROBLEMS.find(p=>p.id===x.problem_id))).toLowerCase().includes(q))&&(!v||x.verdict===v)&&(!d||new Date(x.created_at).toLocaleDateString('sv-SE')===d)).map(({x,i})=>'<details><summary><input type="checkbox" aria-label="选择提交 '+(i+1)+'" value="'+i+'"> '+E(name(PROBLEMS.find(p=>p.id===x.problem_id)))+' · '+E(x.verdict)+' · '+E(stamp(x.created_at))+'</summary><pre>'+E(x.code)+'</pre></details>').join('')||'<p>没有匹配记录。</p>'}
 function compare(){const ids=[...document.querySelectorAll('#lRecords input:checked')].map(x=>Number(x.value));const items=localSubmissions();if(ids.length!==2||items[ids[0]].problem_id!==items[ids[1]].problem_id){toast('请选择同一道题的两次提交','err');return}document.getElementById('lCompare').innerHTML=diff(items[ids[1]].code,items[ids[0]].code)}
 if(state.session?.done&&!(state.history||[]).some(x=>x.id===String(state.session.started))){archive(state.session);save();}
 migrateReview();migrateTagsToMastery();
 const nav=document.createElement('a');nav.href='#/learn';nav.innerHTML='<svg class="ic"><use href="#i-cap"/></svg>学习中心';document.getElementById('navWB').after(nav);
 const oldResult=renderResult;renderResult=function(r){record(r);oldResult(r);if(!session()?.exam){document.getElementById('resultBox')?.insertAdjacentHTML('beforeend','<p class="hintline">本轮已完成，下次回顾：'+(state.review[CUR.id]?.due||'明天')+'</p>');}if(CUR.line!=='text')for(const [i,c] of (r.cases||[]).entries()){if(c.expected!==undefined&&c.stdout!==undefined&&c.expected!==c.stdout)document.querySelectorAll('.caseBody')[i]?.insertAdjacentHTML('beforeend',diff(c.expected,c.stdout))}};
 const oldSequence=problemSequence;problemSequence=function(subject){const ss=roundFor(SET.id);if(ss&&SET.view==='p')return ss.ids.map(id=>PROBLEMS.find(p=>p.id===id)).filter(Boolean);return oldSequence(subject)};
 const oldWrong=wrongbookData;wrongbookData=async function(){const rows=await oldWrong(),index=studyIndex();return rows.map(x=>({...x,is_wrong:x.is_wrong||index.wrong(x)}))};
 viewSubmissions=submissions;
 const oldBundle=progressBundle;progressBundle=function(){return ProgressMap.describe({...oldBundle(),learning:state})};
 const oldExport=exportProgress;
 exportProgress=async function(){
  const stamp=Date.now(),hash=fingerprint();
  try{
   if(!await oldExport())return;
   pull();state.backup=stamp;state.backupHash=hash;
   if(save()){const el=document.getElementById('lBackupStatus');if(el)el.textContent=backupText();}
  }catch(e){toast('备份状态保存失败，请检查存储空间','err');}
 };
 let scrollTimer;addEventListener('scroll',()=>{if(SET.view!=='note'||!document.getElementById('lNote'))return;const slug=SET.slug,y=scrollY;clearTimeout(scrollTimer);scrollTimer=setTimeout(()=>{if(SET.view==='note'&&SET.slug===slug){noteData().y=y;save();updateNoteControls()}},200)},{passive:true});
 document.addEventListener('input',e=>{if(e.target.closest('#app'))captureAnswer();});document.addEventListener('change',e=>{if(e.target.closest('#app'))captureAnswer();});window.addEventListener('hashchange',captureAnswer);window.addEventListener('pagehide',captureAnswer);
 function navState(){const nav=document.querySelector('a[href="#/learn"]');if(nav){const active=SET.view==='learn';nav.classList.toggle('on',active);if(active)nav.setAttribute('aria-current','page');else nav.removeAttribute('aria-current');}}
 addEventListener('storage',event=>{if(event.key!==KEY)return;pull();if(SET.view==='p'){document.querySelectorAll('#lTags input').forEach(el=>{el.checked=!!state.tags?.[CUR?.id]?.includes(el.parentElement.textContent.trim());});banner();}if(SET.view==='learn'&&!document.activeElement?.closest('.learnFields,#snippetForm'))home();});
 const obs=new MutationObserver(()=>{if(busy)return;busy=true;try{navState();restoreAnswer();tags();note();if(SET.view==='p'&&document.querySelector('.ptitle')&&!document.getElementById('learnBanner'))banner();if(SET.view!=='p')document.body.classList.remove('examActive')}finally{busy=false}});obs.observe(document.getElementById('app'),{childList:true,subtree:true});
 setInterval(()=>{const s=session();if(s?.exam&&(!s.owner||s.owner===tabId)){if(Date.now()>=s.deadline)finish(true);else{const el=document.getElementById('lClock');if(el){const n=Math.max(0,Math.ceil((s.deadline-Date.now())/1000));el.textContent='剩余 '+Math.floor(n/60)+':'+String(n%60).padStart(2,'0');}}}},1000);
 const extraStyle=document.createElement('style');extraStyle.textContent=`
.learn [hidden]{display:none!important}#lSummary h1:focus{outline:none}.learnToday{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:20px;background:var(--panel);border:1px solid var(--border);border-radius:10px}.learnToday h2{margin:0 0 8px}.learnToday .hintline{margin:0}.learn .learnAdvanced{padding:12px 0}.learnFields label{min-width:100px}.learnCheck{display:flex!important;align-items:center}.learnChapter>summary{font-weight:600}.learnChapter .learnTable{max-height:none}.learnBanner{padding:12px 20px;position:relative;background:var(--panel)}.learnBannerMain{display:flex;gap:20px;align-items:center;flex-wrap:wrap}.learnBannerMain a{margin-left:auto}.learnBanner .btnrow{margin:8px 0 0}.learnAnswerCard{position:relative}.learnAnswerCard>div{position:absolute;z-index:30;top:30px;left:0;width:300px;max-height:240px;overflow:auto;padding:12px;display:flex;flex-wrap:wrap;gap:6px;background:var(--panel);border:1px solid var(--border);box-shadow:var(--shadow)}body:has(#learnBanner) .crumb+.btnrow{display:none}body:has(#learnBanner) .problemSteps{display:none}.noteReadTools{position:fixed;bottom:22px;right:26px;z-index:40;display:flex;align-items:center;gap:12px;padding:10px;background:var(--panel);border:1px solid var(--border);border-radius:10px;box-shadow:0 4px 22px #0002}.noteReadTools select{padding:7px;color:var(--text);background:var(--panel);border:1px solid var(--border);border-radius:6px}.noteSectionBookmark{font-size:12px;font-weight:400;margin-left:12px;padding:3px 8px;border-radius:5px;border:1px solid var(--border);color:var(--muted);background:var(--panel);cursor:pointer}.noteSectionBookmark[aria-pressed=true]{color:var(--primary);border-color:var(--primary)}.noteMain{padding-bottom:80px}.notesView .hljs-comment,.notesView .hljs-quote{color:#66716b!important}html[data-theme=dark] .notesView .hljs-comment,html[data-theme=dark] .notesView .hljs-quote{color:#a9b9b1!important}@media(prefers-color-scheme:dark){html:not([data-theme=light]) .notesView .hljs-comment,html:not([data-theme=light]) .notesView .hljs-quote{color:#a9b9b1!important}}@media(max-width:800px){.learnToday{align-items:flex-start;flex-direction:column}.noteReadTools{right:12px;left:12px;bottom:12px;flex-wrap:wrap}.learnBannerMain a{margin-left:0}.learnFields select{max-width:100%}}
`;
 const style=document.createElement('style');style.textContent='.learn{max-width:1100px;margin:30px auto}.learn section{padding:24px 0;border-top:1px solid var(--border);margin-top:24px}.learnFields{display:flex;flex-wrap:wrap;gap:16px;margin:18px 0}.learnFields label{display:grid;gap:7px}.learnFields input[type=checkbox]{width:18px;height:18px}.learnFields select{max-width:260px}.learnFields input[type=number]{width:86px}.learn input,.learn select,#lNote select{padding:9px;background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:6px}.learn details{padding:12px 0;border-bottom:1px solid var(--border)}.learn pre,.learnDiff pre{white-space:pre-wrap;overflow-wrap:anywhere}.learnTable{max-height:450px;overflow:auto}.learnBanner{grid-column:1/-1;background:var(--panel2);padding:16px 24px;border-bottom:1px solid var(--border)}.learnBanner .btnrow{margin:10px 0}.learnDiff{display:grid;grid-template-columns:1fr 1fr;gap:14px;min-width:0}.learnDiff>div{min-width:0}.learnDiff mark{background:#ffe3a0;color:#352600}.examActive #resultBox,.examActive #histBox,.examActive .previousCode,.examActive .resultActions{display:none!important}#lTags{padding:14px 0}#lRemote{white-space:pre-wrap}';document.head.append(style);document.head.append(extraStyle);
 return {studyIndex,reviewOverview,reviewPanel,data:()=>state,sync:()=>pull(),update:fn=>{pull();fn(state);return save();},refresh:()=>{pull();if(SET.view==='learn')home();},capture:captureAnswer,canEdit:()=>{const s=roundFor(CUR?.id);return !s?.exam||!s.owner||s.owner===tabId;},roundFor,examAnswer,compactResult,subjectName,subjects,home,chapters,resetForms,retry,exportRound,start,resume,jump,finish,flag,tag,applyReason,tagsOf,syncReviews,pushReviews,markNote,noteStatus,filterSubs,compare,diff,wrong,due};
})();
