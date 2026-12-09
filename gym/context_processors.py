from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext as _, gettext_noop


def i18n_switcher(request):
    return {
        "LANGUAGES": settings.LANGUAGES,
        "CURRENT_LANG": translation.get_language() or settings.LANGUAGE_CODE,
        "JS_I18N": {s: _(s) for s in JS_STRINGS},
    }


# Texts that app.js builds in the browser. They are listed literally so that the
# translation extractor sees them; templates/base.html passes them to the script.
JS_STRINGS = [
    gettext_noop("Show"), gettext_noop("Hide"), gettext_noop("Copied"), gettext_noop("Copy link"),
    gettext_noop("Running the test suite — this takes about a minute…"),
    gettext_noop("Monday"), gettext_noop("Tuesday"), gettext_noop("Wednesday"), gettext_noop("Thursday"), gettext_noop("Friday"), gettext_noop("Saturday"), gettext_noop("Sunday"),
    gettext_noop("about %(n)s of %(c)s people"), gettext_noop("(today)"),
    gettext_noop("%(m)s of %(n)s match"), gettext_noop("%(n)s total"), gettext_noop("showing %(n)s"), gettext_noop("Show %(n)s more"),
]
