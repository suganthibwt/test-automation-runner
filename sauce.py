import os
from decimal import Decimal
from playwright.sync_api import expect

URL='https://www.saucedemo.com/'
CASES={
'TC01':'Valid login opens Products with at least one item',
'TC02':'Invalid password shows a mismatch error and stays on login',
'TC03':'Empty submission shows Username is required',
'TC04':'Locked account sees locked out and stays on login',
'TC05':'Low to high sorts at least two distinct prices numerically',
'TC06':'Add backpack and verify badge 1 and exact cart item',
'TC07':'Remove backpack and verify empty cart and no badge',
'TC08':'Two catalog prices sum to subtotal and subtotal plus tax equals total',
'TC09':'Blank checkout shows First Name is required',
'TC10':'Complete demo checkout and verify confirmation',
'TC11':'Log out and verify login screen and root URL',
'CHECK':'Synthetic demo only. Expect an intentionally incorrect page title'}
def run(p, case, log):
    def el(key): return p.locator(f'[data-test="{key}"]')
    def click(key):
        log.append('Click '+key)
        el(key).click()
    def check(value, description):
        log.append(description)
        if not value: raise AssertionError(description)
    def price(s): return Decimal(s.split('$')[-1].strip())
    log.append('Open demo login')
    p.goto(URL, wait_until='domcontentloaded',timeout=15000)
    if case!='TC03':
        user='locked_out_user' if case=='TC04' else 'standard_user'
        log.append('Enter '+user+(' with invalid password' if case=='TC02' else ''))
        el('username').fill(user)
        el('password').fill('invalid-demo' if case=='TC02' else os.environ['DEMO_PASSWORD'])
    click('login-button')
    errors={'TC02':'do not match','TC03':'Username is required','TC04':'locked out'}
    if case in errors:
        expect(el('error')).to_contain_text(errors[case])
        expect(el('login-button')).to_be_visible()
        expect(p).to_have_url(URL)
        return
    expect(el('title')).to_have_text('Products')
    expect(el('inventory-item').first).to_be_visible()
    if case=='TC01': return
    if case=='CHECK':
        expect(el('title')).to_have_text('INTENTIONAL FAILURE',timeout=700)
        return
    if case=='TC11':
        log.append('Open menu')
        p.locator('#react-burger-menu-btn').click()
        click('logout-sidebar-link')
        expect(el('login-button')).to_be_visible()
        expect(p).to_have_url(URL)
        return
    if case=='TC05':
        log.append('Select price low to high')
        el('product-sort-container').select_option('lohi')
        values=list(map(price,el('inventory-item-price').all_text_contents()))
        check(len(set(values))>1 and values==sorted(values),f'Ascending prices? {values}')
        return
    items=['sauce-labs-backpack']
    if case=='TC08': items.append('sauce-labs-bike-light')
    amount=Decimal(0)
    for name in items:
        key='add-to-cart-'+name
        row=el('inventory-item').filter(has=el(key))
        amount+=price(row.locator('[data-test="inventory-item-price"]').inner_text())
        click(key)
    expect(el('shopping-cart-badge')).to_have_text(str(len(items)))
    click('shopping-cart-link')
    expect(el('inventory-item-name')).to_have_count(len(items))
    expect(el('inventory-item-name').filter(has_text='Sauce Labs Backpack')).to_have_text('Sauce Labs Backpack')
    if case=='TC06': return
    if case=='TC07':
        click('remove-sauce-labs-backpack')
        expect(el('inventory-item')).to_have_count(0)
        expect(el('shopping-cart-badge')).to_have_count(0)
        return
    click('checkout')
    if case=='TC09':
        click('continue')
        expect(el('error')).to_contain_text('First Name is required')
        expect(el('firstName')).to_be_visible()
        return
    log.append('Enter Demo Tester / 620001')
    for key,val in [('firstName','Demo'),('lastName','Tester'),('postalCode','620001')]:
        el(key).fill(val)
    click('continue')
    if case=='TC08':
        sub,tax,total=[price(el(k+'-label').inner_text()) for k in ['subtotal','tax','total']]
        check(sub==amount and total==sub+tax,f'Catalog {amount}, subtotal {sub}, tax {tax}, total {total}')
        return
    if case!='TC10': raise ValueError('Unknown case')
    click('finish')
    expect(el('complete-header')).to_have_text('Thank you for your order!')
