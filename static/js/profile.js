const loading=document.getElementById("profile-loading"),result=document.getElementById("profile-result"),errorBox=document.getElementById("profile-error"),username=window.PROFILE_USERNAME;
function stat(label,value){return `<div class="stat-card"><span>${PX.escape(label)}</span><strong>${PX.formatNumber(value)}</strong></div>`}
function analytics(label,value){return `<div class="analytics-card"><span>${PX.escape(label)}</span><strong>${PX.escape(value)}</strong></div>`}
function renderProfile(data){
 const p=data.profile,a=data.analytics,avatar=document.getElementById("avatar");
 avatar.src=p.avatar_url||"https://placehold.co/200x200/171827/a78bfa?text=PX";
 avatar.onerror=()=>{avatar.src="https://placehold.co/200x200/171827/a78bfa?text=PX"};
 document.getElementById("display-name").textContent=p.display_name;
 document.getElementById("handle").textContent="@"+p.username;
 document.getElementById("bio").textContent=p.bio||"No bio available.";
 document.getElementById("verified").classList.toggle("hidden",!p.verified);
 const link=document.getElementById("profile-link");link.href=p.profile_url;
 document.getElementById("stats-grid").innerHTML=stat("Followers",p.followers)+stat("Following",p.following)+stat("Total likes",p.likes)+stat("Videos",p.video_count);
 const eng=a.estimated_engagement_rate===null?"N/A":`${a.estimated_engagement_rate}%`;
 document.getElementById("analytics-grid").innerHTML=analytics("Videos analyzed",a.videos_analyzed)+analytics("Average views",PX.formatNumber(a.average_views))+analytics("Average likes",PX.formatNumber(a.average_likes))+analytics("Average comments",PX.formatNumber(a.average_comments))+analytics("Average shares",PX.formatNumber(a.average_shares))+analytics("Est. engagement",eng)+analytics("Performance score",`${a.performance_score}/100`);
 let note=a.engagement_note||"Analytics are based on available recent videos.";
 if(a.growth_since_previous_snapshot?.captured_at){const g=a.growth_since_previous_snapshot;note+=` Since previous snapshot: ${g.followers>=0?"+":""}${PX.formatNumber(g.followers)} followers.`}
 else note+=" Historical growth appears after subsequent successful refreshes.";
 if(data.cached)note+=" Showing cached data.";
 document.getElementById("analytics-note").textContent=note;
 const videos=p.videos||[];
 document.getElementById("video-grid").innerHTML=videos.map(v=>`<article class="video-card"><img loading="lazy" src="${PX.escape(v.cover_url||"https://placehold.co/400x500/171827/a78bfa?text=Video")}" alt="Video thumbnail"><p>${PX.escape(v.description||"TikTok video")}</p><small>▶ ${PX.formatNumber(v.views)} views · ♥ ${PX.formatNumber(v.likes)} · ${PX.formatNumber(v.comments)} comments · ↗ ${PX.formatNumber(v.shares)} shares</small>${v.url?`<a class="text-link" href="${PX.escape(v.url)}" target="_blank" rel="noopener">Watch on TikTok ↗</a>`:""}</article>`).join("");
 document.getElementById("empty-videos").classList.toggle("hidden",videos.length>0);
 const top=a.top_video;
 document.getElementById("top-video").innerHTML=top?`<b>${PX.escape(top.description||"Top recent video")}</b><p>${PX.formatNumber(top.views)} views · ${PX.formatNumber(top.likes)} likes · ${PX.formatNumber(top.comments)} comments · ${PX.formatNumber(top.shares)} shares</p>${top.url?`<a class="text-link" target="_blank" rel="noopener" href="${PX.escape(top.url)}">Watch video ↗</a>`:""}`:"No video performance sample available.";
}
async function loadProfile(refresh=false){
 loading.classList.remove("hidden");result.classList.add("hidden");errorBox.classList.add("hidden");
 try{const r=await fetch(`/api/profile/${encodeURIComponent(username)}${refresh?"?refresh=1":""}`),d=await r.json();if(!r.ok)throw Error(d.error||"Could not load profile.");renderProfile(d);loading.classList.add("hidden");result.classList.remove("hidden");loadHistory();}
 catch(e){loading.classList.add("hidden");PX.showError(errorBox,e.message)}
}
async function loadHistory(){
 try{const r=await fetch(`/api/history/${encodeURIComponent(username)}`),d=await r.json(),s=d.snapshots||[];
 const summary=document.getElementById("history-summary"),chart=document.getElementById("history-chart");
 if(!s.length){summary.textContent="No historical snapshots yet. Use Refresh live data periodically to build a growth history.";chart.innerHTML="";return}
 const first=s[0],last=s[s.length-1],delta=last.followers-first.followers;
 summary.textContent=`${s.length} stored snapshots · ${delta>=0?"+":""}${PX.formatNumber(delta)} followers since first snapshot.`;
 const tr=await fetch(`/api/trends/${encodeURIComponent(username)}`);const trend=await tr.json();
 if(trend.projection)summary.textContent+=` Observed average: ${trend.projection.average_daily_follower_change} followers/day; simple 30-day extrapolation: ${PX.formatNumber(trend.projection.projected_followers_30_days)} followers (not a prediction).`;
 const max=Math.max(...s.map(x=>x.followers),1);
 chart.innerHTML=`<div style="display:flex;align-items:end;gap:5px;height:130px">${s.map(x=>`<div title="${PX.formatNumber(x.followers)} followers · ${PX.escape(x.captured_at)}" style="flex:1;min-width:4px;height:${Math.max(3,x.followers/max*100)}%;background:linear-gradient(180deg,#8c78ed,#52c5dc);border-radius:5px 5px 0 0"></div>`).join("")}</div><small class="muted">Each bar is a successful PROFILE-X snapshot; repeated refreshes are needed to build a trend.</small>`;
 }catch(e){document.getElementById("history-summary").textContent="Historical data could not be loaded."}
}
document.getElementById("refresh-profile").addEventListener("click",()=>loadProfile(true));
document.getElementById("copy-profile").addEventListener("click",async()=>{const link=document.getElementById("profile-link").href;try{await navigator.clipboard.writeText(link);document.getElementById("copy-profile").textContent="Copied ✓"}catch(e){document.getElementById("copy-profile").textContent="Copy unavailable"}});
loadProfile();
