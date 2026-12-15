/* SmartSwap v2 - Frontend JavaScript
 * Atomize Design System Aesthetic
 * Responsive, tactile feedback, reduced-motion safe
 */

document.addEventListener('DOMContentLoaded', () => {
    console.log("SmartSwap JS initialized");
    // Reduced-motion detection
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    console.log("Reduced motion preference:", prefersReducedMotion.matches);

    // Initialize all tactile feedback
    initButtonFeedback();
    initCardFeedback();
    initChipFeedback();

    // IntersectionObserver for staggered entrance animations
    if (!prefersReducedMotion.matches) {
        const observerOptions = {
            rootMargin: '0px 0px -60px 0px',
            threshold: 0.1
        };

        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.style.animationPlayState = 'running';
                    observer.unobserve(entry.target);
                }
            });
        }, observerOptions);

        // Observe all animated elements
        document.querySelectorAll('.card, .chip, .err, .footer, .hero h1').forEach(el => {
            el.style.animationPlayState = 'paused';
            observer.observe(el);
        });
    }
});

function initButtonFeedback() {
    document.querySelectorAll('button').forEach(btn => {
        if (!prefersReducedMotion.matches) {
            btn.addEventListener('mouseover', () => {
                btn.style.transform = 'translateY(-3px) scale(1.02)';
                btn.style.transition = 'transform 0.15s cubic-bezier(0.4, 0, 0.2, 1)';
            });
            btn.addEventListener('mousedown', () => {
                btn.style.transform = 'translateY(1px) scale(0.97)';
            });
            btn.addEventListener('mouseup', () => {
                btn.style.transform = '';
            });
            btn.addEventListener('mouseleave', () => {
                btn.style.transform = '';
            });
            btn.addEventListener('focus', () => {
                btn.style.outline = '2px solid var(--accent)';
                btn.style.outlineOffset = '4px';
            });
            btn.addEventListener('blur', () => {
                btn.style.outline = '';
                btn.style.outlineOffset = '';
            });
        } else {
            // No animation for reduced motion
            btn.style.transition = 'none';
        }
    });
}

function initCardFeedback() {
    document.querySelectorAll('.card').forEach(card => {
        if (!prefersReducedMotion.matches) {
            card.addEventListener('mousedown', () => {
                card.style.transform = 'scale(0.96)';
                card.style.transition = 'transform 0.1s cubic-bezier(0.4, 0, 0.2, 1)';
            });
            card.addEventListener('mouseup', () => {
                card.style.transform = '';
            });
            card.addEventListener('mouseleave', () => {
                card.style.transform = '';
            });
            card.addEventListener('focus', () => {
                card.style.outline = '2px solid var(--accent)';
                card.style.outlineOffset = '8px';
                card.style.borderRadius = 'var(--radius-xl)';
            });
            card.addEventListener('blur', () => {
                card.style.outline = '';
                card.style.outlineOffset = '';
                card.style.borderRadius = 'var(--radius-xl)';
            });
        } else {
            card.style.transition = 'none';
        }
    });
}

function initChipFeedback() {
    document.querySelectorAll('.chip').forEach(chip => {
        if (!prefersReducedMotion.matches) {
            chip.addEventListener('mouseover', () => {
                chip.style.transform = 'translateY(-2px) scale(1.03)';
                chip.style.transition = 'transform 0.1s cubic-bezier(0.4, 0, 0.2, 1)';
            });
            chip.addEventListener('mouseup', () => {
                chip.style.transform = '';
            });
            chip.addEventListener('mouseleave', () => {
                chip.style.transform = '';
            });
        }
    });
}