[...document.querySelectorAll('button')].map(b => ({
  text: b.textContent.trim().slice(0, 40),
  visible: !!b.offsetParent,
  disabled: b.disabled,
  type: b.type,
  height: b.getBoundingClientRect().height
}))