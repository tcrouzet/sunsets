if (grille && (location.protocol === "http:" || location.protocol === "https:")) {
  const retirer = document.querySelector("#retirer");
  const message = detail.querySelector('[role="alert"]');
  for (const lien of grille.children) lien.href = "/photo/" + lien.dataset.id;
  document.querySelector("#tri").hidden = false;

  grille.addEventListener("click", event => {
    const lien = event.target.closest("a");
    if (lien && detail.open) retirer.dataset.id = lien.dataset.id;
  });
  detail.addEventListener("close", () => { message.textContent = ""; });
  window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
  retirer.onclick = async () => {
    retirer.disabled = true;
    try {
      const reponse = await fetch("/rejeter/" + retirer.dataset.id, {method: "POST"});
      if (!reponse.ok) throw new Error();
      location.reload();
    } catch {
      message.textContent = "Could not save your choice. Please try again.";
      retirer.disabled = false;
    }
  };
}
