from .models import Season
from .services import get_active_season


def farm_context(request):
    if not request.user.is_authenticated:
        return {}
    active_season = get_active_season(request)
    all_seasons = Season.objects.select_related('farm', 'crop').all()
    is_viewer = (
        not request.user.is_superuser
        and request.user.groups.filter(name='Viewer').exists()
    )
    return {
        'active_season': active_season,
        'all_seasons': all_seasons,
        'is_viewer': is_viewer,
    }
