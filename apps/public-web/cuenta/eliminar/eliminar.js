// Eliminación de cuenta desde la web. Sin dependencias; nada se guarda en el navegador ni va en la
// URL: el código y el comprobante solo viajan en el cuerpo de las peticiones.
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const message = $('message');
  /** Identificador pedido en el paso 1 (solo en memoria). */
  let identifier = null;

  async function api(method, path, body) {
    const headers = { Accept: 'application/json, application/problem+json', 'X-Cupii-Client': 'web' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetch('/api/v1' + path, {
        method,
        headers,
        credentials: 'omit',
        cache: 'no-store',
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw { network: true };
    }
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      throw {
        status: response.status,
        code: data && data.code,
        retry: (data && data.retryAfterSeconds) || Number(response.headers.get('Retry-After')) || 0,
      };
    }
    if (data === null) throw { status: response.status };
    return data;
  }

  function wait(seconds) {
    if (!seconds) return 'unos minutos';
    if (seconds < 60) return Math.ceil(seconds) + ' segundos';
    const minutes = Math.ceil(seconds / 60);
    return minutes === 1 ? '1 minuto' : minutes + ' minutos';
  }

  function describe(error) {
    if (error.network) return 'No hay conexión con el servidor. Comprueba tu red e inténtalo de nuevo.';
    if (error.status === 429) return 'Demasiados intentos. Espera ' + wait(error.retry) + ' y vuelve a probar.';
    if (error.code === 'invalid_code') return 'El código no es válido o ha caducado. Pide uno nuevo.';
    if (error.code === 'phone_invalid') return 'Revisa el número de teléfono.';
    if (error.code === 'phone_not_supported') return 'No admitimos números de ese país.';
    if (error.status === 422) return 'Revisa los datos e inténtalo de nuevo.';
    return 'El servicio no está disponible ahora. Inténtalo más tarde.';
  }

  /** Bloquea el botón mientras se envía y muestra el error con honestidad. */
  async function submit(form, work) {
    const buttons = form.querySelectorAll('button');
    message.textContent = '';
    buttons.forEach((b) => (b.disabled = true));
    try {
      await work();
    } catch (error) {
      message.textContent = describe(error);
    } finally {
      buttons.forEach((b) => (b.disabled = false));
    }
  }

  function show(step) {
    $('step-request').hidden = step !== 'request';
    $('step-confirm').hidden = step !== 'confirm';
    $('step-done').hidden = step !== 'done';
  }

  const method = () => document.querySelector('input[name="method"]:checked').value;

  document.querySelectorAll('input[name="method"]').forEach((input) =>
    input.addEventListener('change', () => {
      $('email-fields').hidden = method() !== 'email';
      $('phone-fields').hidden = method() !== 'phone';
      message.textContent = '';
    }),
  );

  $('request-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const value = $(method()).value.trim();
    if (!value) {
      message.textContent = method() === 'email' ? 'Escribe tu correo.' : 'Escribe tu número.';
      return;
    }
    const body = method() === 'email' ? { email: value } : { phone: value, region: $('region').value };
    void submit(event.target, async () => {
      await api('POST', '/account-deletion/requests', body);
      identifier = body;
      show('confirm');
      $('sent-message').focus();
    });
  });

  $('restart').addEventListener('click', () => {
    identifier = null;
    $('code').value = '';
    $('irreversible').checked = false;
    message.textContent = '';
    show('request');
  });

  const STATUS = {
    completed: 'La eliminación se ha completado, salvo lo que se conserva según «Qué se conserva».',
    storage_pending: 'La cuenta se ha eliminado; las fotos todavía se están borrando del almacenamiento.',
  };

  $('confirm-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const code = $('code').value.trim();
    if (!/^\d{6}$/.test(code)) {
      message.textContent = 'Escribe el código de 6 cifras.';
      return;
    }
    if (!$('irreversible').checked) {
      message.textContent = 'Marca la casilla para confirmar que entiendes que es irreversible.';
      return;
    }
    void submit(event.target, async () => {
      const result = await api('POST', '/account-deletion/confirm', {
        ...identifier,
        code,
        confirm: true,
      });
      identifier = null;
      $('code').value = '';
      $('done-status').textContent = STATUS[result.status] || '';
      $('receipt').textContent = result.receiptToken;
      show('done');
      $('h-done').focus();
    });
  });

  $('status-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const receiptToken = $('token').value.trim();
    const out = $('status-result');
    out.textContent = '';
    if (receiptToken.length < 20) {
      message.textContent = 'Pega el comprobante completo.';
      return;
    }
    void submit(event.target, async () => {
      try {
        const result = await api('POST', '/account-deletion/status', { receiptToken });
        const when = new Date(result.deletedAt).toLocaleDateString('es-ES', {
          day: 'numeric',
          month: 'long',
          year: 'numeric',
        });
        out.textContent = (STATUS[result.status] || '') + ' Fecha: ' + when + '.';
      } catch (error) {
        if (error.status !== 404) throw error;
        out.textContent = 'No encontramos ese comprobante. Caduca a los 30 días.';
      }
    });
  });

  /** Países que admite el servidor para SMS; España por defecto. */
  async function loadRegions() {
    try {
      const providers = await api('GET', '/auth/providers');
      $('sms-off').hidden = providers.phone !== false;
      const names = new Intl.DisplayNames(['es'], { type: 'region' });
      const regions = providers.phoneRegions && providers.phoneRegions.length ? providers.phoneRegions : ['ES'];
      const select = $('region');
      select.textContent = '';
      regions
        .map((code) => ({ code, name: names.of(code) || code }))
        .sort((a, b) => a.name.localeCompare(b.name, 'es'))
        .forEach(({ code, name }) => select.add(new Option(name, code, code === 'ES', code === 'ES')));
    } catch {
      // Sin la lista se mantiene España.
    }
  }

  const CHANNELS = [
    ['privacyEmail', 'Privacidad'],
    ['safetyEmail', 'Seguridad'],
    ['childSafetyEmail', 'Seguridad infantil'],
  ];

  async function loadContacts() {
    const list = $('contacts');
    const item = (text, href) => {
      const li = document.createElement('li');
      if (href) {
        const a = document.createElement('a');
        a.href = href;
        a.textContent = text;
        li.append(a);
      } else li.textContent = text;
      list.append(li);
    };
    try {
      const contacts = await api('GET', '/legal/contacts');
      list.textContent = '';
      CHANNELS.forEach(([key, label]) => {
        const email = contacts[key];
        if (email) item(label + ': ' + email, 'mailto:' + email);
        else item(label + ': Canal pendiente de configurar');
      });
      if (contacts.supportUrl && /^https?:\/\//i.test(contacts.supportUrl)) {
        item('Ayuda y soporte', contacts.supportUrl);
      }
    } catch {
      list.textContent = '';
      item('No hemos podido cargar los contactos. Vuelve a intentarlo más tarde.');
    }
  }

  show('request');
  $('step-status').hidden = false;
  void loadRegions();
  void loadContacts();
})();
