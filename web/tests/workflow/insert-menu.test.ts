import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import InsertStepDivider from '~/components/workflows/InsertStepDivider.vue'

describe('InsertStepDivider', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('opens menu with three step types, emits insert on selection, and closes on Escape', async () => {
    const wrapper = mount(InsertStepDivider, {
      attachTo: document.body,
      props: {
        index: 1,
        totalSteps: 3,
      },
    })

    const trigger = wrapper.find('button.insert-plus-btn')
    expect(trigger.exists()).toBe(true)
    expect(trigger.attributes('aria-label')).toBe('在第 2 步之前插入步骤')

    // Reka UI DropdownMenu 响应 pointerdown 打开菜单
    await trigger.trigger('pointerdown', { button: 0, ctrlKey: false })
    await trigger.trigger('click')
    await nextTick()
    await nextTick()

    const items = Array.from(document.body.querySelectorAll('[role="menuitem"]')) as HTMLElement[]
    expect(items.length).toBe(3)
    expect(items.map(el => el.getAttribute('data-step-type'))).toEqual(['send', 'wait', 'click'])

    // 向菜单容器派发 Escape 关闭菜单
    const menuEl = document.body.querySelector('[role="menu"]') as HTMLElement | null
    expect(menuEl).not.toBeNull()
    menuEl!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
    await nextTick()
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(document.body.querySelectorAll('[role="menuitem"]').length).toBe(0)
    expect(document.activeElement).toBe(trigger.element)

    // 再次打开并点击「等待回复」
    await trigger.trigger('pointerdown', { button: 0, ctrlKey: false })
    await trigger.trigger('click')
    await nextTick()
    await new Promise(resolve => setTimeout(resolve, 20))

    const waitItem = document.body.querySelector('[role="menuitem"][data-step-type="wait"]') as HTMLElement | null
    expect(waitItem).not.toBeNull()
    waitItem!.click()
    await nextTick()

    expect(wrapper.emitted('insert')).toEqual([[1, 'wait']])
    wrapper.unmount()
  })

  it('uses append label when divider is at the end', () => {
    const wrapper = mount(InsertStepDivider, {
      props: {
        index: 3,
        totalSteps: 3,
      },
    })
    expect(wrapper.find('button.insert-plus-btn').attributes('aria-label')).toBe('在末尾添加步骤')
  })
})
