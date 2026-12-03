async function enregistrerChoix(id, action) {
  const reponse = await fetch("/" + action + "/" + id, {method: "POST"});
  if (!reponse.ok) throw new Error();
}

if (location.protocol === "file:") {
  for (const lien of document.querySelectorAll("[data-tri]")) {
    lien.href = new URL(lien.getAttribute("href"), "http://127.0.0.1:8765/");
  }
} else {
  window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
  const grilleLocale = document.querySelector("#grille");
  const retirer = document.querySelector("#retirer");
  const vue = document.querySelector("main[data-vue]")?.dataset.vue;
  if (grilleLocale && retirer) {
    for (const lien of grilleLocale.children) lien.href = "/photo/" + lien.dataset.id;
    document.querySelector("#tri").hidden = false;
    const detail = document.querySelector("dialog");
    const message = detail.querySelector('[role="alert"]');
    detail.addEventListener("close", () => { message.textContent = ""; });
    retirer.onclick = async () => {
      retirer.disabled = true;
      try {
        await enregistrerChoix(detail.dataset.id, "rejeter");
        location.reload();
      } catch {
        message.textContent = "Could not save your choice. Please try again.";
        retirer.disabled = false;
      }
    };
  }
  if (vue) {
    const rejets = document.querySelector("#rejets");
    if (vue === "rejets") rejets.setAttribute("aria-current", "page");
    const erreur = document.querySelector("#error");
    grilleLocale.addEventListener("change", async event => {
      const caseTri = event.target;
      const carte = caseTri.closest("article");
      caseTri.disabled = true;
      try {
        await enregistrerChoix(carte.dataset.id, vue === "rejets" ? "retablir" : "rejeter");
        const suivante = carte.nextElementSibling || carte.previousElementSibling;
        carte.remove();
        const compteur = rejets.querySelector("span");
        compteur.textContent = Number(compteur.textContent) + (vue === "rejets" ? -1 : 1);
        grilleLocale.querySelectorAll(".rang").forEach((rang, index) => {
          rang.textContent = "#" + (index + 1);
        });
        if (document.activeElement === document.body) {
          (suivante?.querySelector("input") || rejets).focus({preventScroll:true});
        }
        erreur.textContent = "";
      } catch {
        caseTri.checked = false;
        caseTri.disabled = false;
        erreur.textContent = "Could not save your choice. Check that the local gallery server is running and try again.";
      }
    });
  }
}
