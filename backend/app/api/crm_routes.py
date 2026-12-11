"""Role-gated CRM resources."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from app.auth import CRM_ROLES, check_role, current_user

router = APIRouter(prefix="/api/crm")


def allow(resource, user, operation):
    if resource not in CRM_ROLES:
        raise HTTPException(404,"Tài nguyên không tồn tại")
    check_role(user,CRM_ROLES[resource][operation])


@router.get("/dashboard")
def dashboard(request: Request, user: dict = Depends(current_user)):
    return request.app.state.repository.dashboard()


@router.get("/{resource}")
def records(resource: str, request: Request, limit: int = Query(100,ge=1,le=500), user: dict = Depends(current_user)):
    allow(resource,user,0)
    return request.app.state.repository.records(resource,limit)


@router.get("/{resource}/{ident}")
def detail(resource: str, ident: int, request: Request, user: dict = Depends(current_user)):
    allow(resource,user,0)
    return request.app.state.repository.details(resource,ident,user["role"])


@router.post("/customers/{ident}/summary")
def customer_summary(ident: int, request: Request, user: dict = Depends(current_user)):
    allow("customers", user, 0)
    state = request.app.state
    customer = state.repository.details("customers", ident, user["role"])
    return state.agent.customer_summary(customer)


@router.post("/{resource}",status_code=201)
def create(resource: str, payload: dict, request: Request, user: dict = Depends(current_user)):
    allow(resource,user,2)
    return request.app.state.repository.save(resource,payload)


@router.patch("/{resource}/{ident}")
@router.put("/{resource}/{ident}")
def edit(resource: str, ident: int, payload: dict, request: Request, user: dict = Depends(current_user)):
    allow(resource,user,1)
    if resource=="orders" and user["role"]=="sales" and payload.keys()-{"status","payment_status"}:
        raise HTTPException(403,"Sales chỉ được cập nhật trạng thái đơn và thanh toán")
    return request.app.state.repository.save(resource,payload,ident)


@router.delete("/{resource}/{ident}",status_code=204)
def delete(resource: str, ident: int, request: Request, user: dict = Depends(current_user)):
    allow(resource,user,2)
    request.app.state.repository.delete(resource,ident)
