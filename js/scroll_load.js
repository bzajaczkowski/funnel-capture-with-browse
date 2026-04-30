(async () => {
  const h = document.body.scrollHeight;
  for (let y = 0; y < h; y += 400) {
    window.scrollTo(0, y);
    await new Promise(r => setTimeout(r, 180));
  }
  window.scrollTo(0, 0);
  await new Promise(r => setTimeout(r, 300));
})()