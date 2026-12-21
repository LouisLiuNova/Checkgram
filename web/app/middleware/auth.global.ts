export default defineNuxtRouteMiddleware(async (to) => {
  const auth = useAuth()
  const isSetupRoute = to.path === '/setup'
  const isLoginRoute = to.path === '/login'

  const setup = await auth.checkSetupStatus()
  if (!setup.initialized) {
    if (!isSetupRoute)
      return navigateTo('/setup')
    return
  }

  if (isSetupRoute) {
    return navigateTo(auth.isAuthenticated.value ? '/' : '/login')
  }

  if (!auth.checked.value) {
    await auth.fetchMe()
    auth.checked.value = true
  }

  if (!auth.isAuthenticated.value && !isLoginRoute) {
    return navigateTo('/login')
  }

  if (auth.isAuthenticated.value && isLoginRoute) {
    return navigateTo('/')
  }
})
