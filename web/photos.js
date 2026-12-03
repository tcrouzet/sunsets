const grille = document.querySelector("#grille");
const detail = document.querySelector("dialog");
grille?.addEventListener("click", event => {
  const lien = event.target.closest("a[data-date]");
  if (!lien || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  const {article, date, dateSource, image} = lien.dataset;
  const photo = detail.querySelector("img");
  photo.src = lien.href;
  photo.alt = lien.title;
  detail.dataset.id = lien.dataset.id || "";
  const prefix = {publication: "Published on ", photo: "Photo date · ", archive: "Archive month · "};
  const format = dateSource === "archive" ? {month: "long", year: "numeric"} : {dateStyle: "long"};
  document.querySelector("#date-publication").textContent = date
    ? (prefix[dateSource] || prefix.publication) + new Intl.DateTimeFormat("en-US", {...format, timeZone: "UTC"}).format(new Date(date))
    : "Publication date unavailable";
  for (const [selecteur, url] of [["#article", article], ["#image-publiee", image]]) {
    const destination = document.querySelector(selecteur);
    destination.hidden = !url;
    if (url) destination.href = url;
    else destination.removeAttribute("href");
  }
  document.querySelector("#image-absente").hidden = Boolean(image);
  detail.showModal();
});
document.querySelector("#fermer").onclick = () => detail.close();
detail.addEventListener("click", event => {
  if (!event.target.closest("img, a, button, #tri")) detail.close();
});

const pleinEcran = document.querySelector("#plein-ecran");
const erreurEcran = document.querySelector("#erreur-ecran");
function actualiserPleinEcran() {
  const actif = Boolean(document.fullscreenElement);
  pleinEcran.setAttribute("aria-label", actif ? "Exit full screen" : "Enter full screen");
  pleinEcran.querySelector("path").setAttribute("d", actif
    ? "M3 8h5V3 M16 3v5h5 M21 16h-5v5 M8 21v-5H3"
    : "M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6");
  erreurEcran.textContent = "";
}
if (pleinEcran && document.fullscreenEnabled) {
  actualiserPleinEcran();
  pleinEcran.hidden = false;
  document.addEventListener("fullscreenchange", actualiserPleinEcran);
  pleinEcran.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen({navigationUI: "hide"});
    } catch {
      erreurEcran.textContent = "The browser could not switch screen mode.";
    }
  };
}

const apercu = document.querySelector("#apercu");
if (apercu && grille) {
  let attente;
  function masquerApercu() {
    clearTimeout(attente);
    apercu.hidden = true;
    apercu.removeAttribute("src");
  }
  grille.addEventListener("pointerover", event => {
    const lien = event.target.closest("a");
    if (lien && lien.contains(event.relatedTarget)) return;
    masquerApercu();
    if (!lien || event.pointerType === "touch" || event.buttons || detail.open) return;
    attente = setTimeout(() => {
      apercu.classList.toggle("gauche", event.clientX > innerWidth / 2);
      apercu.src = lien.href;
    }, 120);
  });
  apercu.onload = () => { apercu.hidden = !apercu.hasAttribute("src") || detail.open };
  grille.addEventListener("pointerleave", masquerApercu);
  window.addEventListener("blur", masquerApercu);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") masquerApercu();
  });
  grille.addEventListener("click", masquerApercu);
}
