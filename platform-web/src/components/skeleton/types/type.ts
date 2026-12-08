import { baseSkeletonProps } from '../props'
import type {ExtractPropTypes} from 'vue';

export type BaseSkeletonProps =  Partial<ExtractPropTypes<ReturnType<typeof baseSkeletonProps>>>
