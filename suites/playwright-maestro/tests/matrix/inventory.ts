export const TENANTS = ['alpha','beta'] as const;
export const SKUS = ['LAMP','MUG','CABLE'] as const;
export const QUANTITIES = [1,2,10] as const;
export type Tenant = typeof TENANTS[number];
export type Sku = typeof SKUS[number];
export type Case = { id:string; workflow:Workflow; tenant:Tenant; sku:Sku; quantity:number; invalid?: 'zero'|'over-limit'|'blank-customer'; kind:'cross'|'web'; description:string; expected:string; };
export const PRODUCTS = { LAMP:{name:'Desk Lamp',price:2500}, MUG:{name:'Travel Mug',price:1500}, CABLE:{name:'USB Cable',price:800} };
const workflows = {
  'web-native-dismiss':['Web creates; mobile manager dismisses confirmation','Processing persisted; one created event'],
  'web-native-cancel':['Web creates; mobile manager confirms cancellation','Cancelled persisted; one created and one cancelled event'],
  'web-own-viewer-processing':['Web creates; same-tenant mobile viewer reads processing order','Visible details; no create/cancel control; processing audit unchanged'],
  'web-own-viewer-cancelled':['Web creates and cancels; same-tenant mobile viewer reads cancelled order','Visible details; no create/cancel control; cancelled audit unchanged'],
  'web-other-manager':['Web creates; other-tenant mobile manager cannot access order','Foreign order absent; own reference visible; forbidden order/audit API returns 404'],
  'web-other-viewer':['Web creates; other-tenant mobile viewer cannot access order','Foreign order absent; own reference visible; no create/cancel control; API returns 404'],
  'native-web-manager-cancel':['Mobile manager creates; web manager locates and cancels','Order persisted with correct price and tenant; single cancel event; native refresh shows cancelled'],
  'native-web-own-viewer':['Mobile manager creates; same-tenant web viewer reads','Order and price visible; no write controls; processing audit unchanged'],
  'web-cancel-native-manager':['Web manager creates and cancels; mobile manager reads cancelled record','Correct details; cancelled status; cancel action absent; two audit events'],
  'web-invalid-native-check':['Web submits invalid creation; mobile verifies no new order','Validation error; existing marker visible; order count and audit unchanged'],
  'native-invalid-web-check':['Mobile submits invalid creation; web verifies no new order','Validation error; existing marker visible; order count and audit unchanged'],
  'web-filter-projection':['Web creates and switches status filters before and after cancel','Processing/cancelled filters and total price project exact current state; audit consistent'],
} as const;
export type Workflow = keyof typeof workflows;
export const inventory:Case[]=[];
const add=(workflow:Workflow,tenant:Tenant,sku:Sku,quantity:number,kind:'cross'|'web',invalid?:Case['invalid'])=>{
 const [description,expected]=workflows[workflow];
 const code=kind==='cross'?'XM':'WB';
 const n=inventory.filter(c=>c.kind===kind).length+1;
 inventory.push({id:code+'-'+String(n).padStart(3,'0'),workflow,tenant,sku,quantity,invalid,kind,description,expected});
};
for(const flow of Object.keys(workflows).slice(0,9) as Workflow[])
 for(const tenant of TENANTS) for(const sku of SKUS) for(const quantity of QUANTITIES) add(flow,tenant,sku,quantity,'cross');
for(const flow of ['web-invalid-native-check','native-invalid-web-check'] as const)
 for(const tenant of TENANTS) for(const sku of SKUS) for(const invalid of ['zero','over-limit','blank-customer'] as const)
  add(flow,tenant,sku,invalid==='zero'?0:invalid==='over-limit'?11:1,'cross',invalid);
for(const tenant of TENANTS) for(const sku of SKUS) for(const quantity of QUANTITIES) add('web-filter-projection',tenant,sku,quantity,'web');
export const crossCases=inventory.filter(c=>c.kind==='cross');
export const webCases=inventory.filter(c=>c.kind==='web');
export const title=(c:Case)=>`${c.id} ${c.workflow} | ${c.tenant} ${c.sku} qty=${c.quantity}${c.invalid?' '+c.invalid:''}`;
