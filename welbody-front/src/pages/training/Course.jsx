// One course: the admin builds it and follows who has it; a staff member works through it.
import { useAuth } from '../../contexts/AuthContext'
import CourseAdmin from './CourseAdmin'
import CoursePlayer from './CoursePlayer'

export default function Course() {
  const { can } = useAuth()
  return can('training.manage') ? <CourseAdmin /> : <CoursePlayer />
}
