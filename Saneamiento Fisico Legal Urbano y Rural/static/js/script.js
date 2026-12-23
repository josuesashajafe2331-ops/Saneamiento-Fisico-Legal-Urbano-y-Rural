// ==========================================
// Saneamiento Físico Legal Urbano y Rural - main.js
// ==========================================

const prefiereMenosMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

document.addEventListener('DOMContentLoaded', function () {
    initNavbar();
    initActiveLink();
    initScrollAnimations();
    initCounters();
    initContactForm();
    initSmoothScroll();
    initCarousel();
    initBackToTop();
    initParallax();
    initCookies();
});

// ==========================================
// NAVBAR: EFECTO AL HACER SCROLL
// ==========================================
function initNavbar() {
    const navbar = document.getElementById('mainNavbar');
    if (!navbar) return;

    const actualizar = () => {
        navbar.classList.toggle('scrolled', window.scrollY > 50);
    };

    actualizar(); // por si la página carga ya con scroll
    window.addEventListener('scroll', actualizar, { passive: true });

    // Cierra el menú móvil al tocar un enlace
    const menu = document.getElementById('navbarNav');
    if (menu && typeof bootstrap !== 'undefined') {
        menu.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', () => {
                if (menu.classList.contains('show')) {
                    bootstrap.Collapse.getOrCreateInstance(menu).hide();
                }
            });
        });
    }
}

// ==========================================
// MARCA AUTOMÁTICAMENTE LA PÁGINA ACTUAL EN EL MENÚ
// (así no tienes que poner class="active" a mano en cada HTML)
// ==========================================
function initActiveLink() {
    const links = document.querySelectorAll('#navbarNav .nav-link');
    if (!links.length) return;

    let actual = window.location.pathname.split('/').pop();
    if (!actual) actual = 'index.html';

    let encontrado = false;
    links.forEach(link => {
        const destino = (link.getAttribute('href') || '').split('#')[0];
        if (destino === actual) encontrado = true;
    });
    if (!encontrado) return; // si no coincide ninguno, deja el HTML como está

    links.forEach(link => {
        const destino = (link.getAttribute('href') || '').split('#')[0];
        link.classList.toggle('active', destino === actual);
    });
}

// ==========================================
// ANIMACIONES AL HACER SCROLL
// Usa tu clase .animate-on-scroll y además se la agrega
// automáticamente a las secciones principales.
// ==========================================
function initScrollAnimations() {
    const automaticos = [
        '.stat-card', '.about-image-wrapper', '.about-content',
        '.section-header', '.service-card', '.feature-box',
        '.value-card-container', '.org-card-container', '.team-card-container',
        '.service-detail-section', '.card-mision-vision', '.contact-info-item',
        '.map-container'
    ].join(',');

    // Agrega la clase (con un pequeño retraso escalonado)
    document.querySelectorAll(automaticos).forEach((el, i) => {
        if (el.closest('.hero-section')) return;
        el.classList.add('animate-on-scroll');
        el.style.transitionDelay = `${(i % 4) * 0.12}s`;
    });

    const elementos = document.querySelectorAll('.animate-on-scroll');
    if (!elementos.length) return;

    // Si el usuario prefiere menos movimiento, se muestra todo de una vez
    if (prefiereMenosMovimiento || !('IntersectionObserver' in window)) {
        elementos.forEach(el => el.classList.add('visible'));
        return;
    }

    const observer = new IntersectionObserver((entries, obs) => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            const el = entry.target;
            el.classList.add('visible');
            obs.unobserve(el);

            // Al terminar la animación se limpia, para que no estorbe a los efectos hover
            setTimeout(() => {
                el.classList.remove('animate-on-scroll', 'visible');
                el.style.transitionDelay = '';
            }, 1500);
        });
    }, { threshold: 0.1, rootMargin: '0px 0px -50px 0px' });

    elementos.forEach(el => observer.observe(el));
}

// ==========================================
// CONTADORES ANIMADOS
// Uso: <h3 class="counter" data-target="1200">0</h3>
// Si el número es mayor a 100 se le agrega un "+" al final (como lo tenías).
// ==========================================
function initCounters() {
    const counters = document.querySelectorAll('.counter');
    if (!counters.length) return;

    const formatoFinal = (target) => target + (target > 100 ? '+' : '');

    const animar = (el) => {
        const target = parseInt(el.getAttribute('data-target'), 10) || 0;

        if (prefiereMenosMovimiento) {
            el.textContent = formatoFinal(target);
            return;
        }

        const duracion = 2000;
        const inicio = performance.now();

        const paso = (ahora) => {
            const progreso = Math.min((ahora - inicio) / duracion, 1);
            const suavizado = 1 - Math.pow(1 - progreso, 3); // empieza rápido y frena al final
            el.textContent = progreso < 1
                ? Math.floor(suavizado * target)
                : formatoFinal(target);
            if (progreso < 1) requestAnimationFrame(paso);
        };
        requestAnimationFrame(paso);
    };

    if (!('IntersectionObserver' in window)) {
        counters.forEach(animar);
        return;
    }

    // Un solo observer para todos los contadores
    const observer = new IntersectionObserver((entries, obs) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                animar(entry.target);
                obs.unobserve(entry.target);
            }
        });
    }, { threshold: 0.5 });

    counters.forEach(c => observer.observe(c));
}

// ==========================================
// FORMULARIO DE CONTACTO
// ==========================================
function initContactForm() {
    const form = document.getElementById('contactForm');
    if (!form) return;

    // Caja de mensajes (sin usar alert)
    let aviso = document.getElementById('formMensaje');
    if (!aviso) {
        aviso = document.createElement('div');
        aviso.id = 'formMensaje';
        aviso.setAttribute('role', 'alert');
        form.prepend(aviso);
    }

    const mostrar = (tipo, texto) => {
        aviso.className = `alert alert-${tipo} mb-4`;
        aviso.innerHTML = texto;
        aviso.scrollIntoView({ behavior: prefiereMenosMovimiento ? 'auto' : 'smooth', block: 'center' });
    };

    form.addEventListener('submit', function (e) {
        e.preventDefault();

        const data = Object.fromEntries(new FormData(form));
        const obligatorios = ['nombre', 'apellido', 'email', 'telefono', 'asunto', 'mensaje'];

        // Limpia errores anteriores
        form.querySelectorAll('.is-invalid').forEach(el => el.classList.remove('is-invalid'));

        // Campos vacíos
        const vacios = obligatorios.filter(campo => !data[campo] || !String(data[campo]).trim());
        vacios.forEach(campo => {
            const input = form.querySelector(`[name="${campo}"]`);
            if (input) input.classList.add('is-invalid');
        });
        if (vacios.length) {
            mostrar('warning', '<i class="bi bi-exclamation-triangle-fill me-2"></i>Por favor, complete todos los campos obligatorios.');
            return;
        }

        // Email válido
        const emailValido = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(data.email.trim());
        if (!emailValido) {
            form.querySelector('[name="email"]').classList.add('is-invalid');
            mostrar('warning', '<i class="bi bi-exclamation-triangle-fill me-2"></i>Ingrese un correo electrónico válido.');
            return;
        }

        // Teléfono válido (mínimo 7 dígitos)
        const digitos = data.telefono.replace(/\D/g, '');
        if (digitos.length < 7) {
            form.querySelector('[name="telefono"]').classList.add('is-invalid');
            mostrar('warning', '<i class="bi bi-exclamation-triangle-fill me-2"></i>Ingrese un número de teléfono válido.');
            return;
        }

        // Datos correctos: se envía al servidor, que guarda la consulta
        const boton = form.querySelector('[type="submit"]');
        if (boton) {
            boton.disabled = true;
            boton.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Enviando...';
        }
        HTMLFormElement.prototype.submit.call(form);
    });

    // Quita el borde rojo en cuanto el usuario vuelve a escribir
    form.addEventListener('input', (e) => e.target.classList.remove('is-invalid'));
}

// ==========================================
// SMOOTH SCROLL (descuenta la altura del navbar fijo)
// ==========================================
function initSmoothScroll() {
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            const href = this.getAttribute('href');
            if (!href || href === '#' || href.length < 2) return;

            const destino = document.querySelector(href);
            if (!destino) return;

            e.preventDefault();
            const navbar = document.getElementById('mainNavbar');
            const offset = navbar ? navbar.offsetHeight : 0;
            const y = destino.getBoundingClientRect().top + window.scrollY - offset;

            window.scrollTo({ top: y, behavior: prefiereMenosMovimiento ? 'auto' : 'smooth' });
        });
    });
}

// ==========================================
// CARRUSEL AUTO-PLAY
// ==========================================
function initCarousel() {
    const el = document.getElementById('heroCarousel');
    if (!el || typeof bootstrap === 'undefined') return;

    // getOrCreateInstance evita crear el carrusel dos veces
    bootstrap.Carousel.getOrCreateInstance(el, {
        interval:   4000,
        wrap: true,
        pause: false
    });
}

// ==========================================
// BOTÓN VOLVER ARRIBA (los estilos están en style.css)
// ==========================================
function initBackToTop() {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'back-to-top';
    btn.innerHTML = '<i class="bi bi-arrow-up"></i>';
    btn.setAttribute('aria-label', 'Volver arriba');
    document.body.appendChild(btn);

    const actualizar = () => btn.classList.toggle('show', window.scrollY > 500);
    actualizar();
    window.addEventListener('scroll', actualizar, { passive: true });

    btn.addEventListener('click', () => {
        window.scrollTo({ top: 0, behavior: prefiereMenosMovimiento ? 'auto' : 'smooth' });
    });
}

// ==========================================
// EFECTO PARALLAX SUAVE (solo si hay elementos con clase .parallax)
// Uso: <img class="parallax" data-speed="0.1">
// ==========================================
function initParallax() {
    const elementos = document.querySelectorAll('.parallax');
    if (!elementos.length || prefiereMenosMovimiento) return;

    let pendiente = false;

    const mover = () => {
        const scrolled = window.scrollY;
        elementos.forEach(el => {
            const speed = parseFloat(el.getAttribute('data-speed')) || 0.5;
            el.style.transform = `translateY(${scrolled * speed}px)`;
        });
        pendiente = false;
    };

    window.addEventListener('scroll', () => {
        if (!pendiente) {
            pendiente = true;
            requestAnimationFrame(mover);
        }
    }, { passive: true });
}

// AVISO DE COOKIES: el mapa de Google solo carga con permiso
function initCookies() {
    const aviso = document.getElementById('avisoCookies');
    const aplicar = (eleccion) => {
        aviso.hidden = !!eleccion;
        const mapa = document.querySelector('iframe[data-src]');
        if (!mapa) return;
        const ok = eleccion === 'todas';
        if (ok) { if (!mapa.src) mapa.src = mapa.dataset.src; } else mapa.removeAttribute('src');
        mapa.hidden = !ok;
        document.getElementById('mapaAviso').hidden = ok;
    };
    let guardado = null;
    try { guardado = localStorage.getItem('cookies'); } catch (e) {}
    aplicar(guardado);
    document.querySelectorAll('[data-cookies]').forEach(b => b.addEventListener('click', () => {
        try { localStorage.setItem('cookies', b.dataset.cookies); } catch (e) {}
        aplicar(b.dataset.cookies);
    }));
    document.getElementById('cambiarCookies')?.addEventListener('click', () => { aviso.hidden = false; });
}
