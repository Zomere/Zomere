import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { ClassRoom, Student, Page } from '@/types'
export const useDirectoryStore = defineStore('directory', () => {
  const classes = ref<ClassRoom[]>([])
  const students = ref<Student[]>([])
  async function load() {
    const [c,s] = await Promise.all([api.get<Page<ClassRoom>>('/classes',{pageSize:100}),api.get<Page<Student>>('/students',{pageSize:500})])
    classes.value = c.list; students.value = s.list
  }
  function reset() { classes.value = []; students.value = [] }
  return { classes, students, load, reset }
})
