(function () {
  'use strict';

  const requests = {
    subscribe: {
      subject: 'درخواست عضویت در سمینارهای RCHEP [subscribe]',
      body: (name, email) => 'درود،\nلطفاً این نشانی را در فهرست سمینارهای مرکز فیزیک انرژی بالا ثبت فرمایید.\nنام: ' + name + '\nرایانامه: ' + email,
      fa: {
        message: 'درخواست شما آماده گردید. لطفاً جهت تکمیل، دکمه زیر را بزنید تا برنامه ایمیل باز شود، سپس فقط دکمه <b>ارسال (Send)</b> را بزنید:',
        button: 'ارسال ایمیل درخواست با یک زنش ✉️',
        instructions: '💡 پس از ارسال، رایانامه‌ای برای شما می‌آید که حاوی پیوند پاسخ است؛ با یک زنش روی آن و زدن دکمه <b>Send</b>، دریافت پیام و صحت نشانی شما قطعی می‌شود.'
      },
      en: {
        message: 'Your request is prepared. Click below to open your email client and send the verification request:',
        button: 'Send Verification Request ✉️',
        instructions: 'Once you receive the confirmation email from RCHEP, simply reply to activate.'
      }
    },
    unsubscribe: {
      subject: 'درخواست لغو عضویت در سمینارهای RCHEP [unsubscribe]',
      body: (_name, email) => 'درود،\nلطفاً نشانی زیر را از فهرست سمینارهای مرکز فیزیک انرژی بالا حذف فرمایید:\n' + email,
      fa: {
        message: 'درخواست لغو عضویت آماده گردید. لطفاً روی دکمه زیر بزنید تا برنامه ایمیل باز شود و دکمه <b>ارسال (Send)</b> را بزنید:',
        button: 'ارسال ایمیل لغو عضویت ✉️',
        instructions: '💡 پس از دریافت ایمیل شما در سامانه شریف، لغو عضویت بی‌درنگ ثبت شده و تأییدیه آن به رایانامه شما فرستاده خواهد شد.'
      },
      en: {
        message: 'Unsubscribe request prepared. Click below to open your email client and send the cancellation email:',
        button: 'Send Unsubscribe Request ✉️',
        instructions: 'Once processed by the Sharif system, you will receive confirmation and no further emails will be sent.'
      }
    }
  };

  document.querySelectorAll('.newsletter-card').forEach(card => {
    const form = card.querySelector('.newsletter-form');
    const name = form.querySelector('input[type="text"]');
    const email = form.querySelector('input[type="email"]');
    const message = card.querySelector('.newsletter-message');
    let activeAction;
    let mailto;

    function renderRequest() {
      if (!activeAction) return;
      const request = requests[activeAction];
      const lang = document.documentElement.lang === 'en' ? 'en' : 'fa';
      const copy = request[lang];
      const linkClass = activeAction === 'subscribe' ? 'btn-primary' : '';

      message.innerHTML = `
        ${copy.message}
        <div><a class="btn newsletter-mailto ${linkClass}">${copy.button}</a></div>
        <div class="newsletter-instructions">${copy.instructions}</div>
      `;
      message.querySelector('a').href = mailto;
      message.dataset.action = activeAction;
      message.hidden = false;
    }

    function prepareRequest(action) {
      const request = requests[action];
      const subject = encodeURIComponent(request.subject);
      const body = encodeURIComponent(request.body(name.value.trim(), email.value.trim()));
      mailto = 'mailto:rchep@physics.sharif.ir?subject=' + subject + '&body=' + body;
      activeAction = action;
      renderRequest();
    }

    form.addEventListener('submit', event => {
      event.preventDefault();
      if (email.value.trim()) prepareRequest('subscribe');
    });
    form.querySelector('.newsletter-unsubscribe').addEventListener('click', () => {
      prepareRequest('unsubscribe');
    });
    document.addEventListener('rchep:languagechange', renderRequest);
  });
}());
