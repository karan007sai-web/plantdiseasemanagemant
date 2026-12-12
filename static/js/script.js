const $ = id => document.getElementById(id);
function message(text = '') {
  $('error').hidden = !text;
  $('error').textContent = text;
  if (text) $('error').scrollIntoView({block:'nearest'});
}
async function post(url, body) {
  const response = await fetch(url, {method:'POST', headers:{'X-Leaf-App':'1'}, body});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(data.error || 'Request failed. Check Flask and try again.');
  return data;
}
if ($('upload')) {
  $('tips').onclick = () => $('guide').showModal();
  $('close').onclick = () => $('guide').close();
  $('remove').onclick = () => {
    if (busy) return;
    resetImage();
    $('browse').focus();
  };
  let selected, busy = false, version = 0;
  function resetImage() {
    selected = null;
    message();
    $('analyze').disabled = true;
    $('preview').hidden = true;
    $('empty').hidden = false;
    $('browse').textContent = 'Browse Image';
    URL.revokeObjectURL($('preview').src);
    $('preview').removeAttribute('src');
    $('remove').hidden = true;
  }
  async function choose(file) {
    if (busy || !file) return;
    const current = ++version;
    resetImage();
    if (!/\.(jpe?g|png)$/i.test(file.name) || !file.size || file.size > 5242880)
      return message('Choose a non-empty JPG, JPEG or PNG up to 5 MB.');
    $('preview').src = URL.createObjectURL(file);
    try { await $('preview').decode(); }
    catch { if (version === current) message('Unable to read image. Choose a different file.'); return; }
    if (version !== current) return;
    if ($('preview').naturalWidth * $('preview').naturalHeight > 20000000)
      return message('Resize the image to 20 megapixels or less.');
    selected = file;
    $('remove').hidden = false;
    $('empty').hidden = true;
    $('preview').hidden = false;
    $('browse').textContent = 'Change Image';
    $('analyze').disabled = false;
  }
  $('browse').onclick = () => $('file').click();
  $('file').onchange = e => { choose(e.target.files[0]); e.target.value = ''; };
  for (const event of ['dragover','dragleave','drop']) {
    $('drop').addEventListener(event, e => {
      e.preventDefault();
      $('drop').classList.toggle('over', event === 'dragover');
      if (event === 'drop') choose(e.dataTransfer.files[0]);
    });
  }
  $('upload').onsubmit = async e => {
    e.preventDefault();
    if (!selected || busy) return;
    message();
    busy = $('remove').disabled = $('browse').disabled = $('analyze').disabled = true;
    $('analyze').textContent = 'Analyzing leaf image...';
    $('analyze').classList.add('spin');
    const form = new FormData();
    form.append('image', selected);
    try { location.assign((await post('/analyze', form)).url); }
    catch (err) { message(err.message); }
    finally {
      busy = $('remove').disabled = $('browse').disabled = $('analyze').disabled = false;
      $('analyze').classList.remove('spin');
      $('analyze').textContent = 'Analyze Leaf';
    }
  };
}
if ($('language')) {
  const cache = {en: JSON.parse($('original').textContent)};
  let active = 'en';
  const menu = $('language');
  menu.value = active;
  menu.onchange = async () => {
    const lang = menu.value;
    message();
    menu.disabled = true;
    $('loading').hidden = false;
    try {
      cache[lang] ??= await post(menu.dataset.url.slice(0,-2) + lang);
      document.querySelectorAll('[data-field]').forEach(el => {
        const value = cache[lang][el.dataset.field];
        el.lang = lang;
        if (Array.isArray(value)) {
          el.replaceChildren(...(value.length ? value : ['—']).map(text => {
            const li = document.createElement('li');
            li.textContent = text;
            return li;
          }));
        } else el.textContent = value;
      });
      active = lang;
    } catch (err) { menu.value = active; message(err.message); }
    finally { menu.disabled = false; $('loading').hidden = true; }
  };
}

// Nothing runs on a timer. Tilt is scheduled only after a pointer movement.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let off = reduced.matches;
try { off ||= localStorage.getItem('motion') === 'off'; } catch {}
function motion() {
  document.body.classList.toggle('still', off);
  $('motion').textContent = off ? 'Motion off' : 'Motion on';
  $('motion').setAttribute('aria-pressed', String(!off));
}
motion();
$('motion').onclick = () => {
  off = !off;
  motion();
  try { localStorage.setItem('motion', off ? 'off' : 'on'); } catch {}
};
if (matchMedia('(hover:hover) and (pointer:fine)').matches) {
  document.querySelectorAll('.tilt').forEach(box => {
    let frame;
    box.onpointermove = e => {
      if (off || reduced.matches) return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const rect = box.getBoundingClientRect();
        box.style.setProperty('--x', (e.clientX-rect.left)/rect.width-.5);
        box.style.setProperty('--y', (e.clientY-rect.top)/rect.height-.5);
      });
    };
    box.onpointerleave = () => {
      cancelAnimationFrame(frame);
      box.style.removeProperty('--x');
      box.style.removeProperty('--y');
    };
  });
}
function swap(img, art, label='') {
  const src = '/static/' + art + '.webp';
  if (img.getAttribute('src') === src) return;
  img.src = src;
  img.alt = label;
  if (!off && !reduced.matches) img.animate(
    [{opacity:.3, transform:'perspective(750px) rotateY(45deg) scale(.8)'}, {opacity:1,transform:'none'}],
    {duration:380,easing:'ease-out'});
}
if ($('figure')) {
  const objects = [['plant','Tomato plant'],['camera','Leaf camera'],['scope','Microscope'],['archive','Field records']];
  let current = 0;
  function step(delta) {
    current = (current + delta + objects.length) % objects.length;
    swap($('figure'), ...objects[current]);
    $('scene').textContent = '0'+(current+1)+' / '+objects[current][1];
  }
  $('next').onclick = () => step(1);
  $('prev').onclick = () => step(-1);
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      document.querySelectorAll('[data-art]').forEach(el => el.classList.toggle('active', el === entry.target));
      swap($('demo'),entry.target.dataset.art);
    }
  },{rootMargin:'-48% 0px -48% 0px'});
  document.querySelectorAll('[data-art]').forEach(el => observer.observe(el));
}
if ($('search')) $('search').oninput = e => {
  let count = 0;
  document.querySelectorAll('tbody tr').forEach(row => {
    row.hidden = !row.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase());
    if (!row.hidden) count++;
  });
  $('noMatch').hidden = count > 0;
};
