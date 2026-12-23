import { createRouter, createWebHashHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import type { Role } from '@/types'
const both:Role[]=['teacher','admin']
// 使用 hash 路由：静态托管（纯文件服务器，无 SPA history 回退）下刷新任意子页面都不会 404。
const router=createRouter({history:createWebHashHistory(),scrollBehavior:()=>({top:0}),routes:[
  {path:'/login',component:()=>import('@/views/LoginView.vue'),meta:{title:'登录',public:true}},
  {path:'/',component:()=>import('@/layouts/MainLayout.vue'),children:[
    {path:'',redirect:'/dashboard'},
    {path:'dashboard',component:()=>import('@/views/DashboardView.vue'),meta:{title:'教学工作台',roles:both}},
    {path:'classes/:id/students',component:()=>import('@/views/StudentsView.vue'),meta:{title:'班级学生',roles:both}},
    {path:'classes-manage',component:()=>import('@/views/ClassesView.vue'),meta:{title:'班级维护',roles:['admin']}},
    {path:'students/:id',component:()=>import('@/views/StudentProfileView.vue'),meta:{title:'学生个人档案',roles:both}},
    {path:'answers/tower',component:()=>import('@/views/AnswersView.vue'),meta:{title:'十四星塔',roles:both}},
    {path:'answers/npc',component:()=>import('@/views/AnswersView.vue'),meta:{title:'NPC 对话答题',roles:both}},
    {path:'story',component:()=>import('@/views/StoryView.vue'),meta:{title:'剧情与学习进度',roles:both}},
    {path:'homework',component:()=>import('@/views/HomeworkView.vue'),meta:{title:'行动工坊',roles:both}},
    {path:'reflections',component:()=>import('@/views/ReflectionsView.vue'),meta:{title:'感悟墙审核',roles:both}},
    {path:'stats',component:()=>import('@/views/StatsView.vue'),meta:{title:'统计与教学提醒',roles:both}},
    {path:'reports',component:()=>import('@/views/ReportsView.vue'),meta:{title:'报表与导出',roles:both}},
    {path:'teachers',component:()=>import('@/views/TeachersView.vue'),meta:{title:'教师管理',roles:['admin']}},
    {path:'security',component:()=>import('@/views/SecurityView.vue'),meta:{title:'权限与数据安全',roles:['admin']}},
    {path:'system',component:()=>import('@/views/SystemView.vue'),meta:{title:'系统状态',roles:['tech']}},
    {path:'403',component:()=>import('@/views/ErrorView.vue'),meta:{title:'无权访问'}},
    {path:':pathMatch(.*)*',component:()=>import('@/views/ErrorView.vue'),meta:{title:'页面不存在'}}
  ]}
]})
router.beforeEach(async to=>{
  const auth=useAuthStore();await auth.restore()
  if(!to.meta.public&&!auth.user)return {path:'/login'}
  if(to.path==='/login'&&auth.user)return auth.home
  const roles=to.meta.roles as Role[]|undefined
  if(roles&&auth.user&&!roles.includes(auth.user.role))return '/403'
  if(to.params.id&&to.path.startsWith('/classes/')&&auth.user?.role==='teacher'&&!auth.user.classIds.includes(String(to.params.id)))return '/403'
  document.title=`${String(to.meta.title||'教师端')} · 栖光镇`
})
export default router
