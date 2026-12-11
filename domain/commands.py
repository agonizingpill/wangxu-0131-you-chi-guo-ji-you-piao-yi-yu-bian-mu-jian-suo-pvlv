"""Operating permissions and route names for the service."""
from domain import postage_issues, philatelic_names, translations, numbering, adjudications, print_runs

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-issue': (postage_issues.register, TEAM),
    'revise-issue': (postage_issues.revise, TEAM),
    'withdraw-issue': (postage_issues.withdraw, ADMIN),
    'browse-issue': (postage_issues.browse, ALL),
    'revisions-issue': (postage_issues.revisions, TEAM),
    'get-issue': (postage_issues.current, ALL),
    'compare-perforations': (postage_issues.evaluate, ALL),
    'register-collector-name': (philatelic_names.register, TEAM),
    'revise-collector-name': (philatelic_names.revise, TEAM),
    'withdraw-collector-name': (philatelic_names.withdraw, ADMIN),
    'browse-collector-name': (philatelic_names.browse, ALL),
    'revisions-collector-name': (philatelic_names.revisions, TEAM),
    'get-collector-name': (philatelic_names.current, ALL),
    'find-collector-name': (philatelic_names.evaluate, ALL),
    'register-translation': (translations.register, TEAM),
    'revise-translation': (translations.revise, TEAM),
    'withdraw-translation': (translations.withdraw, ADMIN),
    'browse-translation': (translations.browse, ALL),
    'revisions-translation': (translations.revisions, TEAM),
    'get-translation': (translations.current, ALL),
    'inspect-language-bridge': (translations.evaluate, ALL),
    'register-catalog-leaf': (numbering.register, TEAM),
    'revise-catalog-leaf': (numbering.revise, TEAM),
    'withdraw-catalog-leaf': (numbering.withdraw, ADMIN),
    'browse-catalog-leaf': (numbering.browse, ALL),
    'revisions-catalog-leaf': (numbering.revisions, TEAM),
    'get-catalog-leaf': (numbering.current, ALL),
    'catalog-number': (numbering.evaluate, ALL),
    'register-inspection-receipt': (adjudications.register, TEAM),
    'revise-inspection-receipt': (adjudications.revise, TEAM),
    'withdraw-inspection-receipt': (adjudications.withdraw, ADMIN),
    'browse-inspection-receipt': (adjudications.browse, ALL),
    'revisions-inspection-receipt': (adjudications.revisions, TEAM),
    'get-inspection-receipt': (adjudications.current, ALL),
    'check-inspection-receipt': (adjudications.evaluate, ALL),
    'preview-print-run': (print_runs.preview, TEAM),
    'submit-print-run': (print_runs.submit, TEAM),
    'get-print-run': (print_runs.current, ALL),
    'browse-print-run': (print_runs.browse, ALL),
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)
