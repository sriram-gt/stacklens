import React from 'react'
import { formatId } from './display'
export function OrderCard({id}: {id:number}){
  return <section>{formatId(id)}</section>
}
