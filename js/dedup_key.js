(()=>{
  const els = [...document.querySelectorAll('h1,h2,h3,[role=heading]')];
  const vis = els.find(el => el.offsetParent && el.textContent?.trim() && el.textContent.trim() !== 'Modal');
  return location.href + '::' + ((vis?.textContent?.trim() || '').slice(0, 80));
})()