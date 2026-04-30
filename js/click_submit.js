(()=>{
  const btn = document.querySelector('button[type="submit"]');
  if (!btn) return 'no submit button found';
  btn.click();
  return 'clicked: ' + btn.textContent.trim();
})()