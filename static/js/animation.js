document.addEventListener("DOMContentLoaded", () => {
    const canvas = document.getElementById("particleCanvas");
    const introScreen = document.getElementById("introScreen");
    const skipButton = document.getElementById("skipIntro");

    // Agar required HTML elements nahi mile
    if (!canvas || !introScreen) {
        console.error("Intro animation elements not found.");
        return;
    }

    const ctx = canvas.getContext("2d");

    let stars = [];
    let animationFrame;
    let introFinished = false;

    // Canvas size
    function resizeCanvas() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
        createStars();
    }

    // Create white stars
    function createStars() {
        stars = [];

        const starCount = Math.min(
            180,
            Math.floor((window.innerWidth * window.innerHeight) / 7000)
        );

        for (let i = 0; i < starCount; i++) {
            stars.push({
                x: Math.random() * canvas.width,
                y: Math.random() * canvas.height,
                radius: Math.random() * 1.7 + 0.3,
                opacity: Math.random() * 0.7 + 0.3,
                speed: Math.random() * 0.015 + 0.003,
                phase: Math.random() * Math.PI * 2
            });
        }
    }

    // Draw stars on pure black background
    function drawStars() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        const time = Date.now() * 0.001;

        stars.forEach((star) => {
            const twinkle =
                0.5 + 0.5 * Math.sin(time * star.speed * 100 + star.phase);

            const opacity = star.opacity * (0.4 + twinkle * 0.6);

            ctx.beginPath();
            ctx.arc(star.x, star.y, star.radius, 0, Math.PI * 2);

            ctx.fillStyle = `rgba(255, 255, 255, ${opacity})`;
            ctx.shadowBlur = star.radius > 1.3 ? 8 : 3;
            ctx.shadowColor = "#ffffff";
            ctx.fill();
        });

        ctx.shadowBlur = 0;

        animationFrame = requestAnimationFrame(drawStars);
    }

    // Finish intro and open homepage
    function exitIntro() {
        if (introFinished) return;

        introFinished = true;

        if (animationFrame) {
            cancelAnimationFrame(animationFrame);
        }

        introScreen.classList.add("screenExit");

        setTimeout(() => {
            window.location.href = "/home";
        }, 1000);
    }

    // Skip intro button
    if (skipButton) {
        skipButton.addEventListener("click", exitIntro);
    }

    // Start animation
    resizeCanvas();
    drawStars();

    window.addEventListener("resize", resizeCanvas);

    // Automatically open homepage after 7 seconds
    setTimeout(exitIntro, 7000);
});