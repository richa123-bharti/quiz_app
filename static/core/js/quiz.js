document.addEventListener('DOMContentLoaded', function () {
    const timerElement = document.getElementById('time-remaining');
    const answerForm = document.getElementById('answer-form');

    if (!timerElement || !answerForm) {
        return;
    }

    let timeLeft = parseInt(timerElement.textContent, 10);
    if (Number.isNaN(timeLeft) || timeLeft <= 0) {
        answerForm.submit();
        return;
    }

    const intervalId = setInterval(function () {
        timeLeft -= 1;
        if (timeLeft <= 0) {
            clearInterval(intervalId);
            timerElement.textContent = 0;
            answerForm.submit();
            return;
        }
        timerElement.textContent = timeLeft;
    }, 1000);
});
