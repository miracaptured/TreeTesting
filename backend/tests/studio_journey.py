from uuid import uuid4
from playwright.sync_api import expect


def check(session, backend, button, errors):
    author = session()
    author.get_by_text('Зарегистрироваться', exact=True).click()
    form = author.locator('app-register')
    form.get_by_placeholder('Эл. почта').fill(uuid4().hex + '@example.invalid')
    form.get_by_placeholder('Пароль').fill(uuid4().hex)
    form.get_by_placeholder('Имя пользователя').fill('Тестовый автор')
    button(form, 'Подтвердить').click()
    dashboard = author.locator('app-profile')
    expect(dashboard.locator('mat-table')).to_be_visible()
    expect(dashboard.locator('mat-row')).to_have_count(0)
    author.on('dialog',lambda d:d.accept())
    dashboard.locator('[routerlink="/new-survey"]').click()
    f = author.frame_locator('app-studio iframe')
    f.locator('#exampleStudy').click()
    expect(f.locator('.unit')).to_have_count(4)
    f.locator('#logicMode').click()
    f.locator('#ruleExample').click()
    f.locator('#draft').click()
    row = dashboard.locator('mat-row').first
    expect(row).to_contain_text('Черновик')
    expect(row.locator('button:has([svgicon=share])')).to_be_disabled()
    row.locator('a:has([svgicon=edit])').click()
    expect(f.locator('.unit')).to_have_count(4)
    f.locator('#publish').click()
    row.locator('button:has([svgicon=share])').click()
    code = author.evaluate('navigator.clipboard.readText()')
    assert code.startswith('ia-')
    print('PASS draft and publish', flush=True)
    row.locator('a:has([svgicon=analytics])').click()
    expect(f.locator('#pages')).to_contain_text('Пока нет')
    f.locator('#dashboard').click()
    for path in ('skip','goal','other'):
        page = session()
        page.get_by_placeholder('Введите код исследования').fill(code)
        button(page,'Найти исследование').click()
        g = page.frame_locator('app-studio iframe')
        expect(g.locator('#choices .choice').first).to_be_visible()
        if path=='skip':
            g.locator('#skip').click()
        else:
            for label in (['Покупки','Заказы','Получить чек'] if path=='goal' else ['Покупки']):
                g.locator('#choices .choice').filter(has_text=label).first.click()
            g.locator('#finish').click()
            if path=='other':
                expect(g.locator('#sortMsg')).to_be_attached()
                page.on('dialog',lambda d:d.accept())
                g.locator('#tile0').click()
                g.locator('.place').first.click()
                g.locator('#next').click()
            g.locator('#choices label.choice').last.click()
            g.locator('#next').click()
            g.locator('#free').fill('Из личного кабинета')
            g.locator('#next').click()
        expect(g.locator('#pages')).to_contain_text('Спасибо!')
        page.context.close()
    author.reload(wait_until='domcontentloaded',timeout=60000)
    expect(row.locator('mat-cell').nth(1)).to_have_text('3')
    for _ in range(2):
        row.locator('a:has([svgicon=analytics])').click()
        expect(f.locator('#charts')).to_contain_text('Excel')
        expect(f.locator('#charts')).to_contain_text('1 из 2')
        for i in [1,2,3]:
            f.locator('#sections button').nth(i).click()
            expect(f.locator('#charts')).to_contain_text('Excel')
        expect(f.locator('#charts')).to_contain_text('Из личного кабинета')
        with author.expect_download() as download:
            button(f,'Все задания выборки в Excel').click()
        assert download.value.path().stat().st_size>100
        f.locator('#dashboard').click()
    assert not errors, errors
    print('PASS Studio branches, report and export',flush=True)
