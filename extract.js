() => {
  const all = [...document.body.querySelectorAll('*')];
  const name = document.body.innerText.split('\n').map(s => s.trim()).filter(Boolean)[0];
  const heads = all.filter(e => e.innerText && e.innerText.trim() === name &&
    ![...e.children].some(c => c.innerText && c.innerText.trim() === name)).slice(1); // [0] = page header
  if (!heads.length) return { name, posts: [] };
  let list = heads[0];
  while (!heads.every(h => list.contains(h))) list = list.parentElement;
  // descend while only one child holds posts
  for (;;) {
    const kids = [...list.children].filter(k => heads.some(h => k.contains(h)));
    if (kids.length === 1) list = kids[0]; else break;
  }
  const posts = [...list.children].filter(k => heads.some(h => k.contains(h))).map(c => ({
    text: c.innerText,
    imgs: [...new Set([...c.querySelectorAll('img')].filter(i => i.naturalWidth >= 200).map(i => i.src))],
  }));
  return { name, posts };
}
