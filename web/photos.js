const grille = document.querySelector("#grille");
const detail = document.querySelector("dialog");
function formatDate(value) {
  const format = value.length === 7 ? {month: "long", year: "numeric"} : {dateStyle: "long"};
  return new Intl.DateTimeFormat("en-US", {...format, timeZone: "UTC"}).format(new Date(value));
}
grille?.addEventListener("click", event => {
  const lien = event.target.closest("a[data-date]");
  if (!lien || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  const {article, date, dateSource, image, photoDate, entryKind, entryDate, entryHeading, entryText} = lien.dataset;
  const photo = detail.querySelector("img");
  photo.src = lien.href;
  photo.alt = lien.title;
  detail.dataset.id = lien.dataset.id || "";
  const prise = detail.querySelector("#date-photo");
  prise.hidden = !photoDate || (photoDate.length === 7 && (dateSource === "publication" || entryDate));
  prise.textContent = prise.hidden ? "" : (photoDate.length === 7 ? "Archive month · " : "Photo date · ") + formatDate(photoDate);
  detail.querySelector("#date-publication").textContent = date && dateSource === "publication"
    ? "Article published · " + formatDate(date) : "Publication date unavailable";
  detail.querySelector("#carnet").hidden = !entryKind;
  const labels = {day: "Journal entry", cover: "Journal cover", article: "Article excerpt"};
  detail.querySelector("#source-carnet").textContent = (labels[entryKind] || "") + (entryDate ? " · " + formatDate(entryDate) : "");
  detail.querySelector("#titre-carnet").textContent = entryHeading || "";
  const dateExtrait = detail.querySelector("#date-extrait");
  const {textDate, textUrl} = lien.dataset;
  dateExtrait.hidden = !textDate;
  dateExtrait.textContent = textDate ? "Text from the " + (textDate < entryDate ? "previous" : "following") + " day · " + formatDate(textDate) : "";
  const passage = detail.querySelector("#texte-carnet");
  passage.lang = entryText ? "fr" : "en";
  passage.textContent = entryText || ({day: "No written entry for this day.", cover: "No dated entry could be identified for this cover photo.", article: "No accompanying paragraph."}[entryKind] || "");
  const journal = textUrl || lien.dataset.entryUrl;
  for (const [selecteur, url] of [["#article", article], ["#image-publiee", image], ["#lien-carnet", journal !== article && journal]]) {
    const destination = document.querySelector(selecteur);
    destination.hidden = !url;
    if (url) destination.href = url;
    else destination.removeAttribute("href");
  }
  document.querySelector("#image-absente").hidden = Boolean(image);
  detail.showModal();
  detail.scrollTop = 0;
});
document.querySelector("#fermer").onclick = () => detail.close();
detail.addEventListener("click", event => {
  if (!event.target.closest("img, a, button, #tri, #carnet")) detail.close();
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
