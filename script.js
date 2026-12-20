document.addEventListener('DOMContentLoaded', () => {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Scroll animations
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                observer.unobserve(entry.target);
            }
        });
    }, { threshold: 0.1 });
    document.querySelectorAll('.fade-in').forEach(el => observer.observe(el));

    // --- HUD simulation: the card changes and a touchdown moves the first matchup ---
    const cards = [
        { team: 'var(--cyan)', pos: 'QB', name: 'M. Carter', meta: 'Team A', tag: '#1', tagClass: 'rank', points: 25.0 },
        { team: 'var(--amber)', pos: 'WR', name: 'D. Brooks', meta: '🏈 TOUCHDOWN', points: '+6.4', alert: true, scores: true },
        { team: 'var(--purple)', pos: 'RB', name: 'T. Hayes', meta: 'Ankle', tag: 'QUES', tagClass: 'ques', points: 13.6, alert: true }
    ];
    const start = { a: 115.3, b: 119.8 };
    const huds = document.querySelectorAll('[data-live]');

    function renderCard(hud, card) {
        const el = hud.querySelector('.hud-card');
        el.style.setProperty('--team', card.team);
        el.querySelector('.hud-photo b').textContent = card.pos;
        el.querySelector('.hud-who strong').textContent = card.name;
        el.querySelector('.hud-who span').textContent = card.meta;
        const tag = el.querySelector('.hud-tag');
        tag.hidden = !card.tag;
        tag.textContent = card.tag || '';
        tag.className = `hud-tag ${card.tagClass || ''}`;
        el.querySelector('.hud-points').textContent =
            typeof card.points === 'number' ? card.points.toFixed(1) : card.points;
        // A new timer element restarts its animation
        el.querySelector('.hud-timer')?.remove();
        if (card.alert) {
            const timer = document.createElement('div');
            timer.className = 'hud-timer';
            el.append(timer);
        }
        el.classList.remove('enter');
        void el.offsetWidth;
        el.classList.add('enter');
    }

    function renderScore(hud, a, b) {
        const [scoreA, scoreB] = hud.querySelectorAll('.m1 .hud-scores span');
        const [barA, barB] = hud.querySelectorAll('.m1 .score-bar span');
        scoreA.textContent = a.toFixed(1);
        scoreB.textContent = b.toFixed(1);
        scoreA.classList.toggle('leading', a > b);
        scoreB.classList.toggle('leading', b > a);
        const share = a / (a + b) * 100;
        barA.style.width = `${share}%`;
        barB.style.width = `${100 - share}%`;
    }

    if (!reducedMotion) {
        let step = 0;
        let touchdowns = 0;
        setInterval(() => {
            if (document.hidden) return;
            step = (step + 1) % cards.length;
            const card = cards[step];
            if (card.scores) touchdowns = (touchdowns + 1) % 3;
            huds.forEach(hud => {
                renderCard(hud, card);
                renderScore(hud, start.a + touchdowns * 6.4, start.b);
            });
        }, 4500);
    }

    // --- Terminal typewriter ---
    const command = document.getElementById('terminal-command').textContent;
    const typed = document.getElementById('terminal-typed');
    const cursor = document.getElementById('terminal-cursor');
    const nextPrompt = document.getElementById('terminal-new-prompt');
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

    async function runTerminal() {
        while (true) {
            nextPrompt.hidden = true;
            cursor.hidden = false;
            typed.textContent = '';
            for (const char of command) {
                typed.textContent += char;
                await wait(70 + Math.random() * 60);
            }
            await wait(900);
            cursor.hidden = true;
            nextPrompt.hidden = false;
            await wait(5000);
        }
    }

    if (reducedMotion) {
        typed.textContent = command;
    } else {
        const terminalObserver = new IntersectionObserver((entries) => {
            if (entries.some(entry => entry.isIntersecting)) {
                terminalObserver.disconnect();
                runTerminal();
            }
        }, { threshold: 0.2 });
        terminalObserver.observe(document.querySelector('.terminal-container'));
    }

    // Copy button
    const copyBtn = document.getElementById('terminal-copy-btn');
    copyBtn.addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(command);
        } catch (err) {
            console.error('Failed to copy text: ', err);
            return;
        }
        copyBtn.textContent = 'Copied!';
        copyBtn.classList.add('copied');
        setTimeout(() => {
            copyBtn.textContent = 'Copy';
            copyBtn.classList.remove('copied');
        }, 2000);
    });

    // Show the install steps after a click on the Mac download, once it has a link
    document.getElementById('download-mac').addEventListener('click', (event) => {
        if (event.currentTarget.hasAttribute('href')) {
            document.getElementById('install-guide').scrollIntoView();
        }
    });
});
