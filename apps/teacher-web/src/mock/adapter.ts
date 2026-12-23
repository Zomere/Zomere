import { AxiosError, type AxiosAdapter } from 'axios'
import { mockService, MockError } from './service'
export const mockAdapter: AxiosAdapter = async config => {
  await new Promise(resolve=>setTimeout(resolve,140))
  try {
    const raw=config.data as unknown
    const body:Record<string,unknown>=typeof raw==='string'?JSON.parse(raw):raw&&typeof raw==='object'?raw as Record<string,unknown>:{}
    const token=String(config.headers.Authorization||'').replace(/^Bearer /,'')
    const data=await mockService.handle(config.method||'GET',config.url||'/',config.params||{},body,token)
    return {data:{code:0,data:structuredClone(data),message:'ok'},status:200,statusText:'OK',headers:{},config}
  } catch(e) {
    const status=e instanceof MockError?e.status:500
    const message=e instanceof Error?e.message:'演示服务异常'
    throw new AxiosError(message,String(status),config,undefined,{status,statusText:message,headers:{},config,data:{code:status,message}})
  }
}
