"""Shared interactions for the task-based navigation and setup wizard."""


def navigate(page, destination):
    primary = {
        'protocol': 'overview',
        'search': 'explorer',
        'import': 'explorer',
        'duplicates': 'explorer',
        'filters': 'explorer',
        'suggestions': 'screen',
    }.get(destination, destination)
    button = page.locator(f'#appMenu [data-view={primary}]')
    if not button.is_visible():
        page.locator('#menuToggle').click()
    button.click()
    if destination in ('duplicates', 'filters'):
        page.locator('.library-tools summary').click()
    if destination == 'import':
        page.locator('#sectionNav [data-view=search]').click()
        page.locator('[data-collection-view=import]').click()
    elif destination != primary:
        page.locator(f'#sectionNav [data-view={destination}]').click()


def confirm_setup(page):
    while page.locator('#setupNext').is_visible():
        page.locator('#setupNext').click()


def open_review(page):
    navigate(page, 'screen')
    if page.viewport_size['width'] > 760 and not page.locator('.queue').is_visible():
        page.locator('#sidebarToggle').click()


def select_run(page, run_id):
    project_id = page.evaluate('(id) => runs.find(r => r.id === id).project_id', run_id)
    if page.locator('#projects').input_value() != project_id:
        page.select_option('#projects', project_id)
        page.wait_for_function('(id) => current.project_id === id', arg=project_id)
    page.select_option('#runs', run_id)
    page.wait_for_function('(id) => current.id === id', arg=run_id)
