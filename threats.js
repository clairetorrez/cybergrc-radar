(function(){
  "use strict";
  const $=id=>document.getElementById(id);
  const statuses=["Confirmed","Reported","Unverified claim"];
  const level=score=>score>=85?"Very high":score>=65?"High":score>=45?"Moderate":"Watch";
  const rank=(items,filters={})=>{
    const now=filters.now||new Date();
    const today=new Date(now.toISOString().slice(0,10)+"T00:00:00Z").getTime();
    const query=(filters.query||"").trim().toLowerCase();
    const days=Number(filters.days||14);
    return items.filter(x=>{
      const age=(today-Date.parse(x.date+"T00:00:00Z"))/86400000;
      return age>=0&&age<=days&&(!filters.category||x.category===filters.category)&&(!filters.status||x.status===filters.status)&&(!query||[x.title,x.organization,x.summary,x.impact,...(x.cves||[]),...x.sources.map(s=>s.name)].join(" ").toLowerCase().includes(query));
    }).sort((a,b)=>filters.sort==="recent"?b.date.localeCompare(a.date)||b.score-a.score:b.score-a.score||b.date.localeCompare(a.date));
  };
  if(typeof module!=="undefined"&&module.exports){module.exports={rank,level};return;}
  const node=(tag,cls,text)=>{
    const el=document.createElement(tag);
    if(cls)el.className=cls;
    if(text)el.textContent=text;
    return el;
  };
  const validURL=url=>{try{return new URL(url).protocol==="https:";}catch{return false;}};
  const dateFormat=value=>new Date(value+"T00:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
  let items=[],limit=10;
  function render(){
    const ranked=rank(items,{query:$("search").value,category:$("category").value,status:$("status").value,days:$("days").value,sort:$("sort").value});
    $("count").textContent=ranked.length?Math.min(limit,ranked.length)+" of "+ranked.length+" reports":"0 reports";
    $("list").replaceChildren();
    $("more").hidden=ranked.length<=limit;
    if(!ranked.length){$("list").append(node("p","empty","No reports match your filters."));return;}
    for(const x of ranked.slice(0,limit)){
      const row=node("article","report"),sign=node("div","significance"),body=node("div");
      const label=level(x.score);
      sign.append(node("div","score",String(x.score)),node("div","level "+label.toLowerCase().replaceAll(" ","-"),label),node("div","score-caption","Significance"));
      const meta=node("div","meta");
      if(x.organization)meta.append(node("span","organization",x.organization));
      meta.append(node("time",null,dateFormat(x.date)),node("span",null,x.category),node("span","status "+x.status.toLowerCase().replaceAll(" ","-"),x.status));
      body.append(meta,node("h2",null,x.title));
      if(x.summary)body.append(node("p",null,x.summary));
      const impact=node("p","impact");impact.append(node("strong",null,"Why it matters: "),document.createTextNode(x.impact));body.append(impact);
      const links=node("div","sources");
      for(const s of x.sources.filter(s=>validURL(s.url))){
        const a=node("a",null,s.name+" ↗");a.href=s.url;a.target="_blank";a.rel="noopener noreferrer";links.append(a);
      }
      body.append(links);row.append(sign,body);$("list").append(row);
    }
  }
  for(const id of ["search","category","status","days","sort"])$(id).addEventListener(id==="search"?"input":"change",()=>{limit=10;render();});
  $("more").addEventListener("click",()=>{limit+=10;render();});
  fetch("/data/threat_intel.json",{cache:"no-cache"}).then(response=>{if(!response.ok)throw Error("Feed unavailable");return response.json();}).then(data=>{
    items=(Array.isArray(data.items)?data.items:[]).filter(x=>x.title&&x.date&&Number.isFinite(x.score)&&statuses.includes(x.status)&&Array.isArray(x.sources));
    $("freshness").textContent="Updated "+dateFormat(data.updated)+(data.sourcesChecked==null?" · Curated starting snapshot":data.sourcesChecked<data.sourcesTotal?" · Partial source coverage ("+data.sourcesChecked+"/"+data.sourcesTotal+" checked)":"");
    render();
  }).catch(()=>{$("freshness").textContent="Feed unavailable";$("list").replaceChildren(node("p","empty","Unable to load reports. Please refresh to try again."));});
})();
