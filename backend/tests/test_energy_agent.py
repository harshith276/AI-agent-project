import os
import unittest
# Use a separate in-memory test DB; never touch the original database.
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models.user import User
from app.models.appliance import Appliance
from app.models.automation import Automation
from app.services.energy_agent import Device, plan_load, run_energy_cycle, AgentDecision


class PlannerTests(unittest.TestCase):
    def test_selects_best_combination(self):
        p = plan_load(500, [Device(1,'Heater',1500,True,True), Device(2,'Washer',700,True,True),
                           Device(3,'Fan',300,True,True)], 2000)
        self.assertEqual(p.off_ids, (1,))
        self.assertEqual(p.expected_watts, 1500)
        self.assertEqual(p.alternatives, 8)

    def test_prefers_smallest_sufficient_reduction(self):
        p = plan_load(500, [Device(1,'Heater',1500,True,True), Device(2,'Washer',700,True,True)], 2000)
        self.assertEqual(p.off_ids, (2,))
        self.assertEqual(p.expected_watts, 2000)

    def test_priority(self):
        p = plan_load(500,[Device(1,'Protected preference',1000,True,True,5),
                           Device(2,'Flexible',600,True,True,1)], 1600)
        self.assertEqual(p.off_ids,(2,))

    def test_unauthorized_unreachable(self):
        p = plan_load(500,[Device(1,'Essential',1500,True),Device(2,'Flexible',300,True,True)],1000)
        self.assertEqual(p.off_ids,(2,))
        self.assertEqual(p.status,'target_unreachable')

    def test_no_action(self):
        self.assertEqual(plan_load(500,[],1000).status,'within_limit')

    def test_search_limit(self):
        p = plan_load(500,[Device(i,'Flexible',100,True,True) for i in range(17)],1000)
        self.assertEqual(p.status,'search_limit')
        self.assertEqual(p.off_ids,())

    def test_invalid_input(self):
        with self.assertRaises(ValueError): plan_load(500,[Device(1,'Invalid',-5,True)],1000)


class DatabaseTests(unittest.TestCase):
    def test_action_and_log_are_persisted_and_scoped(self):
        engine = create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add_all([User(id=1,email='a@example.test',hashed_password='fixture'),
                        User(id=2,email='b@example.test',hashed_password='fixture')])
            db.add_all([Appliance(id=1,user_id=1,name='Heater',watts=1500,is_active=True),
                        Appliance(id=2,user_id=1,name='Washer',watts=700,is_active=True),
                        Appliance(id=3,user_id=2,name='Other',watts=2000,is_active=True)])
            db.add_all([Automation(user_id=1,name='Heater opt-in',threshold_watts=2000,target_appliance_id=1,is_active=True),
                        Automation(user_id=1,name='Washer opt-in',threshold_watts=2000,target_appliance_id=2,is_active=True),
                        Automation(user_id=1,name='Invalid foreign target',threshold_watts=100,target_appliance_id=3,is_active=True)])
            db.commit()
            self.assertEqual(run_energy_cycle(db,1,500),2000)
            db.commit()
            self.assertTrue(db.get(Appliance,1).is_active)
            self.assertFalse(db.get(Appliance,2).is_active)
            self.assertTrue(db.get(Appliance,3).is_active)
            log=db.query(AgentDecision).one()
            self.assertTrue(log.details['verified'])
            self.assertEqual(log.details['reduction_watts'],700)
            self.assertEqual(run_energy_cycle(db,1,500),2000)
            db.commit()
            self.assertEqual(db.query(AgentDecision).count(),1)
            # A later change in base load causes a new decision.
            self.assertEqual(run_energy_cycle(db,1,900),900)
            db.commit()
            self.assertEqual(db.query(AgentDecision).count(),2)
        engine.dispose()


if __name__ == '__main__': unittest.main()
