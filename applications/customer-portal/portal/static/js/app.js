document.addEventListener("DOMContentLoaded", () => {
    console.log("Enterprise Portal loaded successfully.");

    // Prevent accidental double submission of forms
    const forms = document.querySelectorAll("form");

    forms.forEach((form) => {
        form.addEventListener("submit", () => {
            const submitButton = form.querySelector('button[type="submit"]');

            if (submitButton) {
                submitButton.disabled = true;
                submitButton.textContent = "Processing...";
            }
        });
    });
});
