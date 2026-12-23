import {activeOn,centralDay,httpsUrl,listTerms,matches,matchesInterest,toggleBookmark,zone} from './core.mjs';
const $=id=>document.getElementById(id);
const keys={theme:'lens-theme-v1',saved:'lens-saved-v1',interests:'lens-interests-v1',current:'lens-current-interest-v1'};
const categoryNames=['Politics','Policy','Culture','Religious News','Theology','Faith in Public Life','Local Life','Lead Signals','Business & Development','Community','Celebrate Recovery','12 Steps','Christian Discipleship','Recovery','Starting Over','Self-Help','Habits','Mindset','Food & Nourishment','Cooking at Home','Money','Work','Health','Home','Skills','Practical Life','One Good Thing'];
const label=s=>String(s??'').replace("Artist's","Artist’s");
const originalArt={'dd87847a4f1e49d1923890e1':{url:'./art/shared-table.svg',alt:'Editorial illustration of bowls and vegetables laid out on a shared table'}};
const kindLabels={original:'Original writing',journalism:'Independent reporting',reporting:'Independent reporting',timeless:'Timeless reading',opinion:'Opinion',commentary:'Commentary'};
const els={cards:$('cards'),query:$('query'),category:$('category'),author:$('author')};
let feed=null,savedOnly=false,loadError=false,installPrompt=null,busy=false,shownDay=centralDay();
const read=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}};
const write=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value));return true}catch{return false}};
const valid=a=>a && typeof a.id==='string' && typeof a.title==='string' && typeof a.author==='string' && httpsUrl(a.url);
let saved=read(keys.saved,[]);saved=Array.isArray(saved)?saved.filter(valid):[];
let interests=read(keys.interests,[]);interests=Array.isArray(interests)?interests.filter(i=>i&&typeof i.id==='string'&&typeof i.name==='string'):[];
let currentInterest=read(keys.current,'');
if(typeof currentInterest!=='string')currentInterest='';
let publishedFeeds=[],publishedEditions=new Map();
let editing='';
const interestDialog=$('interest-dialog');
const themeControl=$('theme');
const prefersDark=matchMedia('(prefers-color-scheme: dark)');
function setTheme(value){
  const t=value==='dark'?'dark':'light';
  document.documentElement.dataset.theme=t;
  document.querySelector('meta[name="theme-color"]').content=t==='dark'?'#081426':'#0d1b33';
  themeControl.setAttribute('aria-label',t==='dark'?'Switch to light mode':'Switch to dark mode');
  themeControl.title=t==='dark'?'Light mode':'Dark mode';
}
setTheme(read(keys.theme,prefersDark.matches?'dark':'light'));
themeControl.addEventListener('click',()=>{
  const next=document.documentElement.dataset.theme==='dark'?'light':'dark';
  write(keys.theme,next);setTheme(next);
});
prefersDark.addEventListener('change',e=>{if(!read(keys.theme,null))setTheme(e.matches?'dark':'light')});
const make=(tag,value,css)=>{const el=document.createElement(tag);if(value!=null)el.textContent=value;if(css)el.className=css;return el};
const shortDate=new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
function displayDate(value){const date=new Date(value);return Number.isFinite(+date) ? shortDate.format(date) : 'Date unavailable';}
function populate(select,values,all){
  const previous=select.value;
  select.replaceChildren(new Option(all,''),...values.map(value=>new Option(value,value)));
  if(values.includes(previous))select.value=previous;
}
function external(text,url,className){
  const link=make('a',text,className);link.href=httpsUrl(url);link.target='_blank';link.rel='noopener noreferrer';return link;
}
const editionNames={main:'Main', 'prospecting-local-life':'Prospecting & Local Life','faith-recovery':'Faith & Recovery','starting-over':'Starting Over','practical-life':'Practical Life'};
const motifLabels=[[/art|gallery|theatre|theater|music|culture/i,'Arts'],[/lead|business|development|local/i,'Local'],[/recovery|discipleship|theology|faith|religious/i,'Faith'],[/food|cooking|nourish/i,'Food'],[/money|work|home|skills|practical/i,'Practical'],[/politic|policy/i,'Public life'],[/starting|self-help|habit|mindset|health/i,'Starting over']];
function motif(article){
  const text=[article.category,article.articleType,article.format].join(' ');
  const found=motifLabels.find(([pattern])=>pattern.test(text));
  const box=make('div',null,'thumb motif');box.setAttribute('aria-hidden','true');
  box.innerHTML='<svg viewBox="0 0 64 64" focusable="false"><circle cx="32" cy="27" r="15" fill="none" stroke="currentColor" stroke-width="2.5"/><circle cx="32" cy="27" r="5" fill="currentColor"/><path d="M14 52h36M20 58h24" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>';
  box.append(make('span',found?found[1]:'Reading','motif-label'));return box;
}
function chip(text){return typeof text==='string'&&text.trim()?make('span',text.trim(),'chip'):null}
function card(article){
  const root=make('article',null,'article');
  const savedAt=saved.some(a=>a.id===article.id);
  const ownedIllustration=originalArt[article.id];
  const img=ownedIllustration??article.image;
  const imageUrl=ownedIllustration?.url??httpsUrl(typeof img==='string'?img:img?.url);
  const head=make('div',null,'card-head');
  if(imageUrl){
    const figure=make('figure',null,'thumb');
    const picture=make('img',null,'article-image');picture.src=imageUrl;
    picture.alt=typeof article.imageAlt==='string'&&article.imageAlt?article.imageAlt:(typeof img?.alt==='string'?img.alt:'');
    picture.loading='lazy';picture.decoding='async';picture.width=160;picture.height=160;
    picture.addEventListener('error',()=>figure.replaceWith(motif(article)));
    figure.append(picture);head.append(figure);
  }else head.append(motif(article));
  const heading=make('div',null,'card-heading');
  heading.append(make('p',label(article.category)||'Reading','eyebrow'));
  const title=make('h3');title.append(external(article.title,article.url));heading.append(title);
  const source=typeof article.source==='string'&&article.source?article.source:article.author;
  heading.append(make('p',[article.author,source!==article.author?source:''].filter(Boolean).join(' · '),'byline'));
  head.append(heading);root.append(head);
  // Older cards carried a mechanical "Topics in the article: x, y." summary.
  // Turn that into topic chips and a plain description instead of showing it raw.
  let summary=typeof article.summary==='string'?article.summary.trim():'';
  let topics=Array.isArray(article.topics)?article.topics.filter(t=>typeof t==='string'&&t.trim()).slice(0,5):[];
  const mechanical=summary.match(/^Topics in the article:\s*(.+?)\.?$/i);
  if(mechanical){if(!topics.length)topics=mechanical[1].split(',').map(t=>t.trim()).filter(Boolean).slice(0,5);summary='';}
  if(!summary)summary='A '+(article.articleType||kindLabels[article.kind]||'piece').toLowerCase()+' from '+(source||article.author)+' in '+(label(article.category)||'this edition')+(topics.length?', touching on '+topics.slice(0,3).join(', '):'')+'.';
  root.append(make('p',summary,'summary'));
  const format=typeof article.format==='string'&&article.format?article.format:kindLabels[article.kind];
  const chips=make('div',null,'chips');
  [editionNames[article.edition],article.articleType||format,article.stage,article.location,
   article.eventDate?'Event '+displayDate(article.eventDate):'',
   Number.isFinite(article.readMinutes)&&article.readMinutes>0?article.readMinutes+' min read':'',
   'Published '+displayDate(article.publishedAt),article.archive?'Archived':'']
   .map(chip).filter(Boolean).forEach(c=>chips.append(c));
  if(chips.children.length)root.append(chips);
  const details=make('details',null,'more');
  details.append(make('summary','More about this'));
  const more=make('div',null,'more-body');
  if(article.why){const why=make('p',null,'why');why.append(make('strong','Why it’s here: '),document.createTextNode(article.why));more.append(why);}
  if(topics.length)more.append(make('p','Topics: '+topics.join(', '),'more-line'));
  more.append(make('p','Source: '+(source||article.author)+' · Added '+displayDate(article.addedOn)+(article.venue?' · '+article.venue:'')+(article.eventDate?' · Event '+displayDate(article.eventDate):''),'more-line'));
  const credit=ownedIllustration?'Original editorial illustration':article.imageCredit;
  if(imageUrl&&typeof credit==='string'&&credit)more.append(make('p',credit,'image-credit'));
  details.append(more);root.append(details);
  const actions=make('div',null,'actions'),button=make('button',savedAt?'Bookmarked':'Bookmark','pill');
  button.type='button';button.dataset.id=article.id;button.setAttribute('aria-pressed',String(savedAt));
  button.setAttribute('aria-label',(savedAt?'Remove bookmark: ':'Bookmark: ')+article.title);
  button.addEventListener('click',()=>{
    const old=saved;const next=toggleBookmark(saved,article);
    if(!write(keys.saved,next)){alert('This browser did not allow bookmark storage. Nothing was changed.');return;}
    saved=next;render();
    if(savedOnly&&old.length!==next.length)$('saved-tab').focus();
    else Array.from(els.cards.querySelectorAll('button[data-id]')).find(b=>b.dataset.id===article.id)?.focus();
  });
  actions.append(external('Read original',article.url,'original'),button);root.append(actions);return root;
}
function render() {
  const today=centralDay();
  const interest=interests.find(i=>i.id===currentInterest);
  const published=publishedFeeds.find(i=>'published:'+i.id===currentInterest);
  const displayFeed=published?publishedEditions.get(published.id):feed;
  const articles= savedOnly?saved:(displayFeed?.articles??[]).filter(a=>activeOn(a,today)&&matchesInterest(a,interest));
  const selector=$('interest');
  selector.replaceChildren(new Option('Main edition — Political & Religious',''),...publishedFeeds.map(i=>new Option(i.name,'published:'+i.id)),...interests.map(i=>new Option(i.name,i.id)));
  selector.value=currentInterest;
  selector.disabled=savedOnly;
  $('edit-interest').hidden=savedOnly||!interest;
  $('interest-hint').textContent=published?.description||'Main is political and religious: independent reporting, policy and culture, religious news, theology, and faith in public life. Opinion and commentary are labeled.';
  const normalized=articles.map(a=>({...a,category:label(a.category)}));
  if(!savedOnly)normalized.sort((a,b)=>b.addedOn.localeCompare(a.addedOn));
  const categories=[...new Set([...categoryNames,...normalized.map(a=>a.category).filter(Boolean)])];
  populate(els.category,categories,'All categories');
  populate(els.author,[...new Set(normalized.map(a=>a.author))].sort((a,b)=>a.localeCompare(b)),'All authors');
  const results=normalized.filter(a=>matches(a,{query:els.query.value,category:els.category.value,author:els.author.value}));
  $('saved-count').textContent=saved.length;
  $('saved-tab').setAttribute('aria-pressed',String(savedOnly));
  $('feed-title').textContent=savedOnly?'Saved articles':published?.name??interest?.name??'Main edition';
  $('feed-kicker').textContent=savedOnly?'Your reading list':published?'Curated edition':interest?'Interest feed':'Political & Religious';
  $('count').textContent=displayFeed||savedOnly?results.length+' '+(results.length===1?'article':'articles'):'';
  const format=new Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeStyle:'short',timeZone:zone});
  const timestamp=new Date(displayFeed?.updatedAt??'');
  let status='Checking the edition…';
  if(savedOnly)status='Stored on this device';
  else if (Number.isFinite(+timestamp)) {
    status='Updated '+format.format(timestamp)+' CT';
    if (displayFeed.editionDate && displayFeed.editionDate<today) status+=' · Previous edition';
  } else if(loadError||!busy)status='Update unavailable';
  $('updated').textContent=status;
  const reflection=displayFeed?.reflection;
  const words=typeof reflection==='string'?reflection:reflection?.text;
  const reflectionDay=reflection?.date??displayFeed?.editionDate;
  $('reflection').hidden=savedOnly||!!interest||!words||reflectionDay!==today;
  if(words)$('reflection-text').textContent=words;
  const empty=busy&&!displayFeed&&!savedOnly?'Loading the edition…': (loadError||published)&&!displayFeed&&!savedOnly?'The edition couldn’t load. Reopen the page when you’re online.': els.query.value||els.category.value||els.author.value?'No articles match these filters.': savedOnly?'Bookmark an article to keep it here, even after it leaves the daily feed.':interest?'No matching articles in the active edition yet. Your feed will pick up future matches.':'No verified articles in the active edition yet.';
  els.cards.replaceChildren(...(results.length?results.map(card):[make('p',empty,'empty')]));
}
function resetFilters(){els.query.value='';els.category.value='';els.author.value=''}
function openInterest(id=''){
  const existing=interests.find(i=>i.id===id);
  editing=existing?.id??'';
  $('interest-title').textContent=existing?'Edit personal filter':'New personal filter';
  $('interest-name').value=existing?.name??'';
  $('interest-authors').value=existing?.authorsText??'';
  $('interest-include').value=existing?.includeText??'';
  $('interest-exclude').value=existing?.excludeText??'';
  $('interest-error').hidden=true;
  $('delete-interest').hidden=!existing;
  $('interest-topics').replaceChildren(...categoryNames.map(topic=>{
    const item=make('label',null,'subject'),input=make('input');
    input.type='checkbox';input.name='topic';input.value=topic;input.checked=existing?.topics?.includes(topic)??false;
    item.append(input,document.createTextNode(topic));return item;
  }));
  interestDialog.showModal();
  $('interest-name').focus();
}
function interestError(msg){$('interest-error').textContent=msg;$('interest-error').hidden=false;}
function selectInterest(id){
  currentInterest=id;write(keys.current,id);savedOnly=false;resetFilters();render();
}
$('interest').addEventListener('change',e=>selectInterest(e.target.value));
$('new-interest').addEventListener('click',()=>openInterest());
$('edit-interest').addEventListener('click',()=>openInterest(currentInterest));
$('cancel-interest').addEventListener('click',()=>interestDialog.close());
$('interest-form').addEventListener('submit',event=>{
  event.preventDefault();
  const name=$('interest-name').value.trim();
  const topics=Array.from($('interest-topics').querySelectorAll('input:checked'),c=>c.value);
  const authorsText=$('interest-authors').value.trim(),includeText=$('interest-include').value.trim(),excludeText=$('interest-exclude').value.trim();
  const authors=listTerms(authorsText),include=listTerms(includeText),exclude=listTerms(excludeText);
  if(!name||!(topics.length||authors.length||include.length||exclude.length)){interestError('Give your feed a name and choose at least one rule.');return;}
  if([...interests,...publishedFeeds].some(i=>i.id!==editing&&i.name.toLowerCase()===name.toLowerCase())){interestError('You already have a feed with that name.');return;}
  const id=editing||crypto.randomUUID();
  const next={id,name,topics,authors,include,exclude,authorsText,includeText,excludeText};
  const list=editing?interests.map(i=>i.id===editing?next:i):[...interests,next];
  if(!write(keys.interests,list)){interestError('This browser did not allow the feed to be saved.');return;}
  interests=list;interestDialog.close();selectInterest(id);$('interest').focus();
});
$('delete-interest').addEventListener('click',()=>{
  if(!editing||!confirm('Delete this interest feed? Your bookmarked articles will stay saved.'))return;
  const list=interests.filter(i=>i.id!==editing);
  if(!write(keys.interests,list)){interestError('This browser did not allow the feed to be removed.');return;}
  interests=list;interestDialog.close();selectInterest('');$('interest').focus();
});
$('saved-tab').addEventListener('click',()=>{
  savedOnly=!savedOnly;els.query.value='';els.category.value='';els.author.value='';render();
  $('feed-title').scrollIntoView({block:'nearest'});
});
els.query.addEventListener('input',render);
els.category.addEventListener('change',render);
els.author.addEventListener('change',render);
window.addEventListener('beforeinstallprompt',event=>{event.preventDefault();installPrompt=event});
window.addEventListener('appinstalled',()=>{$('install').hidden=true;installPrompt=null;});
if(matchMedia('(display-mode: standalone)').matches)$('install').hidden=true;
$('install').addEventListener('click',async()=>{
  if(!installPrompt){$('install-help').showModal();return;}
  const prompt=installPrompt;installPrompt=null;
  try{await prompt.prompt();const result=await prompt.userChoice;if(result?.outcome==='accepted')$('install').hidden=true;}
  catch{$('install-help').showModal();}
});
if('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(()=>{});
async function getData(path){
  const response=await fetch(path,{cache:'no-store'});
  if(!response.ok)throw new Error('Edition unavailable');
  return response.json();
}
function readEdition(data){
  if(!data || !Array.isArray(data.articles))throw new Error('Invalid feed');
  return {...data,articles:data.articles.filter(valid)};
}
async function refreshPublished(){
  const index=await getData('./data/interests/index.json');
  const entries=Array.isArray(index?.feeds)?index.feeds.filter(i=>i&&typeof i.id==='string'&&/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(i.id)&&i.id!=='index'&&typeof i.name==='string'):[];
  const editions=await Promise.allSettled(entries.map(async i=>[i.id,readEdition(await getData('./data/interests/'+i.id+'.json'))]));
  for(const result of editions)if(result.status==='fulfilled')publishedEditions.set(...result.value);
  publishedFeeds=entries;
  if(currentInterest.startsWith('published:')&&!entries.some(i=>'published:'+i.id===currentInterest))currentInterest='';
}
async function refresh(){
  if(busy)return;busy=true;render();
  try{
    const [main]=await Promise.allSettled([getData('./data/feed.json').then(readEdition),refreshPublished()]);
    if(main.status==='rejected')throw main.reason;
    feed=main.value;loadError=false;
  }catch{loadError=true;}
  finally{busy=false;render();}
}
window.addEventListener('online',refresh);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')refresh()});
setInterval(()=>{const day=centralDay();if(day!==shownDay){shownDay=day;render();}if(document.visibilityState==='visible')refresh();},5*60_000);
refresh();
